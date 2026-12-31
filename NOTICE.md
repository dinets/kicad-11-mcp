# Source and licensing notes

This is an independent integration. The original MCP scripts, documentation and LDO33 example have no public redistribution license assigned in this draft. The owner must decide their terms before an open-source release.

- The selected Python binding sources in vendor/kipy are from [KiCad Developers](https://gitlab.com/kicad/code/kicad-python) under the [included MIT notice](vendor/LICENSE-kicad-python). The base snapshot is d68a4d4a4589eb1fd263fde4d2c29aa995b63883, with symbol and footprint wrappers from the locally tested integration and generated version metadata. The upstream packaging CLI is omitted.
- The setup downloads [KiCad 11.0.0 RC1 protocol definitions](https://gitlab.com/kicad/code/kicad/-/tree/11.0.0-rc1/api/proto) and generates Python messages locally. The KiCad source definitions carry GPL-3.0-or-later notices. Neither their archive nor generated messages are shipped in this repository.
- KiCad binaries, third-party wheels, system Python and Codex are separate installations. See requirements.txt for pinned packages and hashes. Review upstream terms before distributing a bundle.
