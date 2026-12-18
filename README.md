# index
Package and toolchain index for Byeol - manifests pointing to pod and toolchain releases by version and OS.

## toolchains.stela
The list the byeol launcher installs toolchains from, read at
`https://raw.githubusercontent.com/byeolang/index/main/toolchains.stela`.
Breaking its format means raising `schemaVer`: launchers already out there keep reading it.

New entries come from the `update toolchains` workflow. Daily, or when run by hand
(`gh workflow run update-toolchains.yml -R byeolang/index`), it looks for byeol releases
whose toolchain zips aren't listed, checks each zip the way the launcher would, and opens
a pull request that appends them. Merging it publishes them.

`tools/updateToolchains.py` is temporary, until byeol can do the same job.
