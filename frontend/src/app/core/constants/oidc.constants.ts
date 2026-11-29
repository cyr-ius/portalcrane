/**
 * Portalcrane - OIDC constants
 * Single source of truth for keys shared between the login page and the
 * OIDC callback component.
 */

/** sessionStorage key used to store the CSRF state parameter during the OIDC flow. */
export const OIDC_STATE_KEY = 'pc_oidc_state';

/** sessionStorage key used to store the PKCE code_verifier during the OIDC flow. */
export const OIDC_VERIFIER_KEY = 'pc_oidc_verifier';

/** sessionStorage key used to store the OIDC nonce bound to the id_token. */
export const OIDC_NONCE_KEY = 'pc_oidc_nonce';
