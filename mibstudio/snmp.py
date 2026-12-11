"""Asynchronous SNMP client; no shell, external command or MIB compiler required."""

from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .mib import normalize_oid


@dataclass
class SnmpConfig:
    host: str
    port: int = 161
    version: str = "2c"
    community: str = field(default="public", repr=False)
    timeout: float = 2.0
    retries: int = 1
    username: str = ""
    security: str = "noAuthNoPriv"
    auth_protocol: str = "SHA256"
    auth_password: str = field(default="", repr=False)
    priv_protocol: str = "AES128"
    priv_password: str = field(default="", repr=False)
    context: str = ""

    def validate(self):
        if not self.host.strip() or any(c.isspace() for c in self.host) or "://" in self.host:
            raise ValueError("Saisir une adresse IP (IPv4/IPv6) ou un nom DNS, sans URL.")
        if not 1 <= self.port <= 65535 or not 0.1 <= self.timeout <= 30 or not 0 <= self.retries <= 5:
            raise ValueError("Port, délai ou nombre de tentatives hors limites.")
        if self.version not in ("1", "2c", "3"):
            raise ValueError("Version SNMP invalide.")
        if self.version != "3" and not self.community:
            raise ValueError("La communauté SNMP est obligatoire.")
        if self.version == "3":
            if not self.username:
                raise ValueError("Le nom utilisateur SNMPv3 est obligatoire.")
            if self.security not in ("noAuthNoPriv", "authNoPriv", "authPriv"):
                raise ValueError("Niveau de sécurité SNMPv3 invalide.")
            if self.security != "noAuthNoPriv" and len(self.auth_password) < 8:
                raise ValueError("Le mot de passe d’authentification doit contenir au moins 8 caractères.")
            if self.security == "authPriv" and len(self.priv_password) < 8:
                raise ValueError("Le mot de passe de chiffrement doit contenir au moins 8 caractères.")


@dataclass
class SnmpValue:
    oid: str
    syntax: str
    value: str
    elapsed_ms: float
    ok: bool = True


async def query(
    config: SnmpConfig,
    oids: list[str],
    operation: str,
    emit: Callable[[SnmpValue], None],
    cancel: threading.Event,
    max_rows: int = 1000,
    max_duration: float = 120,
) -> str:
    from pysnmp.hlapi.v3arch import asyncio as snmp
    from pysnmp.proto.rfc1905 import EndOfMibView, NoSuchInstance, NoSuchObject

    config.validate()
    if operation not in ("get", "walk"):
        raise ValueError("Opération SNMP invalide.")
    normalized = [normalize_oid(oid) for oid in oids]
    if not normalized:
        raise ValueError("Renseigner au moins un OID.")
    if not 1 <= max_rows <= 10000:
        raise ValueError("Limite de résultats hors limites.")
    if config.version == "3":
        auth = {
            "SHA": snmp.usmHMACSHAAuthProtocol,
            "SHA256": snmp.usmHMAC192SHA256AuthProtocol,
            "MD5": snmp.usmHMACMD5AuthProtocol,
        }
        privacy = {"AES128": snmp.usmAesCfb128Protocol, "DES": snmp.usmDESPrivProtocol}
        credentials = snmp.UsmUserData(
            config.username,
            authKey=config.auth_password if config.security != "noAuthNoPriv" else None,
            privKey=config.priv_password if config.security == "authPriv" else None,
            authProtocol=auth[config.auth_protocol]
            if config.security != "noAuthNoPriv"
            else snmp.usmNoAuthProtocol,
            privProtocol=privacy[config.priv_protocol]
            if config.security == "authPriv"
            else snmp.usmNoPrivProtocol,
        )
    else:
        credentials = snmp.CommunityData(config.community, mpModel=0 if config.version == "1" else 1)
    engine = snmp.SnmpEngine()
    started = time.monotonic()
    count = 0

    async def cancellable(awaitable):
        task = asyncio.ensure_future(awaitable)
        try:
            while not task.done():
                if cancel.is_set():
                    task.cancel()
                    raise asyncio.CancelledError
                if time.monotonic() - started > max_duration:
                    task.cancel()
                    raise TimeoutError("Durée maximale atteinte ; les résultats partiels sont conservés.")
                await asyncio.wait({task}, timeout=0.1)
            return task.result()
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    try:
        # IPv6 literals and DNS names with AAAA-only records are supported.
        import socket

        infos = await cancellable(
            asyncio.get_running_loop().getaddrinfo(
                config.host.strip().strip("[]"), config.port, type=socket.SOCK_DGRAM
            )
        )
        family, _, _, _, address = min(infos, key=lambda info: info[0] != socket.AF_INET)
        target_class = snmp.Udp6TransportTarget if family == socket.AF_INET6 else snmp.UdpTransportTarget
        target = await cancellable(
            target_class.create((address[0], config.port), timeout=config.timeout, retries=config.retries)
        )
        context = snmp.ContextData(contextName=config.context)
        for oid in normalized:
            if cancel.is_set():
                return f"Annulé · {count} résultat(s)"
            args = (engine, credentials, target, context, snmp.ObjectType(snmp.ObjectIdentity(oid)))
            iterator = (
                snmp.walk_cmd(*args, lexicographicMode=False, lookupMib=False)
                if operation == "walk"
                else None
            )
            request_start = time.monotonic()
            try:
                while True:
                    try:
                        response = await cancellable(
                            anext(iterator) if iterator else snmp.get_cmd(*args, lookupMib=False)
                        )
                    except StopAsyncIteration:
                        break
                    error, status, index, bindings = response
                    if error:
                        raise RuntimeError(
                            f"SNMP : {error}. Vérifier l’adresse, la version, les identifiants et UDP/{config.port}."
                        )
                    if status:
                        raise RuntimeError(f"SNMP : {status.prettyPrint()} (position {index}).")
                    for name, value in bindings:
                        if isinstance(value, EndOfMibView):
                            continue
                        ok = not isinstance(value, (NoSuchInstance, NoSuchObject))
                        emit(
                            SnmpValue(
                                str(name),
                                type(value).__name__,
                                value.prettyPrint(),
                                (time.monotonic() - request_start) * 1000,
                                ok,
                            )
                        )
                        count += 1
                        if count >= max_rows:
                            return f"Limite de {max_rows} résultat(s) atteinte · résultats partiels"
                    if iterator is None:
                        break
                    request_start = time.monotonic()
            finally:
                if iterator is not None:
                    await iterator.aclose()
        return f"Terminé · {count} résultat(s) · {time.monotonic() - started:.1f} s"
    except asyncio.CancelledError:
        return f"Annulé · {count} résultat(s)"
    finally:
        engine.close_dispatcher()
