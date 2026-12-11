# Composants tiers

MIB Studio est sous licence MIT (voir LICENSE). Le binaire inclut des composants tiers qui gardent leurs propres licences :

| Composant | Licence | Projet / sources |
| --- | --- | --- |
| Python | PSF License | https://www.python.org/ |
| Qt / PySide6 Essentials | LGPLv3 et GPLv3 (modules Qt utilisés sous LGPLv3) | https://www.qt.io/qt-for-python — https://code.qt.io/pyside/pyside-setup.git/ |
| Shiboken6 | LGPLv3 | https://code.qt.io/pyside/pyside-setup.git/ |
| PyYAML | MIT | https://github.com/yaml/pyyaml |
| PySNMP | BSD-2-Clause | https://github.com/lextudio/pysnmp |
| pyasn1 | BSD-2-Clause | https://github.com/pyasn1/pyasn1 |
| cryptography | Apache-2.0 ou BSD-3-Clause | https://github.com/pyca/cryptography |
| cffi / pycparser | MIT / BSD-3-Clause | https://github.com/python-cffi/cffi — https://github.com/eliben/pycparser |
| PyInstaller (chargeur) | GPL avec exception de distribution | https://pyinstaller.org/ |

Qt est lié dynamiquement : PyInstaller extrait ses bibliothèques au lancement. Les sources exactes, les avis de licence et les modalités de remplacement des bibliothèques sont disponibles auprès des projets ci-dessus. Les versions utilisées sont indiquées dans requirements.txt et requirements-dev.txt. Les paquets Python installés et le binaire empaqueté conservent leurs données de licence collectées pendant la compilation.

Les MIB importées et les documents fournis par l’utilisateur restent soumis aux droits de leurs auteurs.
