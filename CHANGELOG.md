# Changelog

## [3.13.0](https://github.com/cyr-ius/portalcrane/compare/3.12.0...3.13.0) (2026-11-29)


### Features

* **auth:** Enforce the password policy and a password change at first login ([8bf8f2c](https://github.com/cyr-ius/portalcrane/commit/8bf8f2cc7507d24add3c3f8324268ea972a1e09c))
* **cli:** Set the admin password with portalcrane-admin, never in the logs ([6bea026](https://github.com/cyr-ius/portalcrane/commit/6bea0261c4a4864c051f8452b2e0c037a3609a7a))
* **oidc:** Add PKCE (RFC 7636) to the OIDC authorization-code flow ([bb2fd8a](https://github.com/cyr-ius/portalcrane/commit/bb2fd8ac0dbeb73ddf4506f44892560295705541))


### Bug Fixes

* **account:** Show a generic message when the password change returns a 422 ([4cb5873](https://github.com/cyr-ius/portalcrane/commit/4cb5873da867365108c20e091992a408cb6c8157))
* **bootstrap:** Print the admin password banner on several lines again ([3db7bd9](https://github.com/cyr-ius/portalcrane/commit/3db7bd925f13cc663f6f7d6ac5a4cf1f41be5360))
* **config:** Remove the unused ADMIN_PASSWORD default from .env.example ([9c0bed4](https://github.com/cyr-ius/portalcrane/commit/9c0bed48d1ba8b656d211bc05214c01b2aac0813))
* **deps:** Bump dnspython to 2.9.2 ([0ed699e](https://github.com/cyr-ius/portalcrane/commit/0ed699e706a065b698141e30dbb4a04f01ff891f))
* **deps:** Replace python-jose with PyJWT ([1a396b7](https://github.com/cyr-ius/portalcrane/commit/1a396b726eaf77c017fb179634230d8a2387004b))
* **devcontainer:** Install Docker CE in docker-in-docker on Debian trixie ([ddaeb2a](https://github.com/cyr-ius/portalcrane/commit/ddaeb2a2abcc477d7dcb26dedd68fd05514a3973))
* **docker:** Do not follow links planted in DATA_DIR from the entrypoint ([af33252](https://github.com/cyr-ius/portalcrane/commit/af332525de8d01caa927ee017c35b6f0bb09bf90))
* **docker:** Install the frontend dependencies from the lockfile ([0fb6c35](https://github.com/cyr-ius/portalcrane/commit/0fb6c3510d7dfe1e55486287be3076b0f55e70e8))
* **docker:** Move the supervisord control API to a unix socket ([b7e52a6](https://github.com/cyr-ius/portalcrane/commit/b7e52a67a5c1658bff829cda4359c023d33492a9))
* **docker:** Run registry, trivy and the backend without root ([6f3f406](https://github.com/cyr-ius/portalcrane/commit/6f3f406db25588dd73585f1d1ae46a48b62f9938))
* **logging:** Escape line breaks in log messages ([c7e97ca](https://github.com/cyr-ius/portalcrane/commit/c7e97ca59a9dd9b33d0aa05a661afabdf8e03595))
* **oidc:** Always use S256, bind a nonce and send the callback proofs in the body ([b87177b](https://github.com/cyr-ius/portalcrane/commit/b87177b19cd0f4edd9ce25929eb2bfa1ba3a294e))
* **oidc:** Bound the size of identity provider responses ([07b6fe7](https://github.com/cyr-ius/portalcrane/commit/07b6fe732e2f0021911d7e4b0977eb076b320fba))
* **oidc:** Check the id_token against the configured issuer ([6d9c2b6](https://github.com/cyr-ius/portalcrane/commit/6d9c2b6e7762a5cfdad1cb7dd5353565a4e631f3))
* **oidc:** Verify the id_token signature, issuer and audience ([3db427e](https://github.com/cyr-ius/portalcrane/commit/3db427eda5e2f22b9c50b5aa5ca364e5fb987871))
* **security:** Stop returning raw exception messages to API clients ([ca9e1f8](https://github.com/cyr-ius/portalcrane/commit/ca9e1f8618f77fa33c4c65505682d48e7baf3afe))
* **staging:** Match the source registry by domain, not by substring ([4f6fe1e](https://github.com/cyr-ius/portalcrane/commit/4f6fe1edf13f7907f2900e6677a3e0770e691f1f))
* **system:** Monitor the trivy-server program instead of trivy-db-updater ([5b36517](https://github.com/cyr-ius/portalcrane/commit/5b365170a72b39f6a864183f74ed51ad9928b2dc))
* **trivy:** Never read a requested image reference as a local directory ([5b7d498](https://github.com/cyr-ius/portalcrane/commit/5b7d498b8218e96d4a0e2d4aa0ce4f1e0dfc3f9b))
