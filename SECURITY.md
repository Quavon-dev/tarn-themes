# Security policy

## Reporting a vulnerability

Report vulnerabilities privately through GitHub: open this repository's **Security** tab and choose
**Report a vulnerability**. Please do not open a public issue, pull request or discussion for a
security problem.

This covers the catalog itself: its signing workflow, the signed index, the themes mirrored here and
the store website. A problem in Tarn's handling of themes belongs to
[tarn-browser](https://github.com/Quavon-dev/tarn-browser/security), whose
[security policy](https://github.com/Quavon-dev/tarn-browser/blob/main/SECURITY.md) and response
times apply here too.

## Malicious or compromised themes, effects and backdrops

A theme, effect or backdrop in the catalog that turns out to be harmful is removed from `catalog.json`
and from `themes/`, `effects/` or `backdrops/`, and its file added to `revoked` (`id` and `sha256`);
Tarn withdraws revoked themes, effects and backdrops at its next catalog check. Report one the same
way, through **Report a vulnerability**.
