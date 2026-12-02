# Security

## Reporting a vulnerability

Report it privately through GitHub: open the **Security** tab of this repository and choose
**Report a vulnerability**. Please do not open a public issue for it. You will get an answer within
a few days; a fix ships as a new release.

## Supported versions

Only the latest release is supported. The app checks for updates from this repository's releases.

## Verifying a download

Every release carries `SHA256SUMS` and `SHA256SUMS.sig`, an ECDSA P-256 signature over the checksums
file. The app verifies the signature against the public key built into it before it installs an
update. To check a download by hand, compare its SHA-256 with the line in `SHA256SUMS`.
