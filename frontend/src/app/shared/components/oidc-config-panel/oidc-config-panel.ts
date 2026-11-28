/**
 * Portalcrane - OidcConfigPanel
 * Settings panel that lets admins view and persist OIDC configuration.
 * Delegates all HTTP calls to OidcService.
 */

import { Component, computed, inject, OnInit, signal } from "@angular/core";
import { form, FormField, required, submit } from "@angular/forms/signals";
import { TranslatePipe, TranslateService } from "@ngx-translate/core";
import { firstValueFrom } from "rxjs";

import { OidcAdminSettings, OidcTestResult } from "../../../core/models/auth.models";
import { OidcService } from "../../../core/services/oidc.service";
import { UsersService } from "../../../core/services/users.service";

@Component({
  selector: "app-oidc-config-panel",
  imports: [FormField, TranslatePipe],
  templateUrl: "./oidc-config-panel.html",
  styleUrl: "./oidc-config-panel.css",
})
export class OidcConfigPanel implements OnInit {
  private readonly oidc = inject(OidcService);
  private readonly users = inject(UsersService);
  private readonly translate = inject(TranslateService);

  readonly loading = signal(false);
  readonly saved = signal(false);
  readonly error = signal<string | null>(null);
  readonly showSecret = signal(false);
  readonly testing = signal(false);
  readonly testResult = signal<OidcTestResult | null>(null);
  /**
   * UI-only toggle that unfolds the group-mapping section. When off, roles are
   * managed manually in the users panel and the mapping fields are cleared so
   * the backend does not override each user's role on login.
   */
  readonly groupMappingEnabled = signal(false);
  /**
   * True when at least one OIDC account has already been promoted to admin.
   * Such an account keeps admin access reachable in OIDC-only mode even without
   * the group mapping, so the anti-lockout guard can be satisfied by it.
   */
  readonly hasOidcAdmin = signal(false);
  readonly oidcModel = signal<OidcAdminSettings>({
    enabled: false,
    issuer: "",
    client_id: "",
    client_secret: "",
    redirect_uri: "",
    post_logout_redirect_uri: "",
    response_type: "code",
    scope: "openid profile email groups",
    oidc_only: false,
    admin_group_claim: "",
    admin_group: "",
    user_group_claim: "",
    user_group: "",
    restrict_to_groups: false,
  });

  /**
   * True when OIDC-only mode is requested but admin access cannot be guaranteed:
   * neither the admin group mapping is configured nor an OIDC account has been
   * promoted to admin. Mirrors the backend anti-lockout guard so the user is
   * warned before the save call is rejected with a 400.
   */
  readonly oidcOnlyMissingAdmin = computed(() => {
    const m = this.oidcModel();
    if (!m.oidc_only) return false;
    const hasAdminGroup = m.admin_group_claim.trim().length > 0 && m.admin_group.trim().length > 0;
    return !hasAdminGroup && !this.hasOidcAdmin();
  });

  oidcForm = form(this.oidcModel, (p) => {
    required(p.issuer);
    required(p.client_id);
    required(p.redirect_uri);
    required(p.scope);
  });

  ngOnInit(): void {
    this.load();
  }

  /** Fetch the current OIDC settings from the backend. */
  load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.oidc.getAdminSettings().subscribe({
      next: (s) => {
        this.oidcModel.set(s);
        this.groupMappingEnabled.set(this.hasAnyMapping(s));
        this.loading.set(false);
      },
      error: (err) => {
        this.error.set(err?.error?.detail ?? this.translate.instant("OIDC.ERR_LOAD"));
        this.loading.set(false);
      },
    });
    // Non-blocking: detect an already-promoted OIDC admin so OIDC-only mode can
    // be enabled without the group mapping. A failure here just leaves the
    // stricter guard in place.
    this.users.getUser().subscribe({
      next: (list) => {
        this.hasOidcAdmin.set(list.some((u) => u.auth_source === "oidc" && u.is_admin));
      },
      error: () => this.hasOidcAdmin.set(false),
    });
  }

  /** Persist the form values to the backend. */
  save(): void {
    this.saved.set(false);
    this.error.set(null);

    submit(this.oidcForm, async (f) => {
      const formData = f().value() as OidcAdminSettings;
      try {
        await firstValueFrom(this.oidc.saveAdminSettings(formData));
        this.saved.set(true);
        setTimeout(() => this.saved.set(false), 3000);
      } catch (err: unknown) {
        const httpErr = err as { error?: { detail?: string } };
        this.error.set(httpErr?.error?.detail ?? this.translate.instant("OIDC.ERR_SAVE"));
      }
    });
  }

  /** True when any group-mapping field carries a value. */
  private hasAnyMapping(m: OidcAdminSettings): boolean {
    return !!(
      m.admin_group_claim ||
      m.admin_group ||
      m.user_group_claim ||
      m.user_group ||
      m.restrict_to_groups
    );
  }

  /**
   * Toggle the group-mapping section. Turning it off clears every mapping field
   * so the backend reverts to manual role management (roles set in the users
   * panel are then preserved across logins instead of being overwritten).
   */
  onGroupMappingToggle(event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    this.groupMappingEnabled.set(checked);
    if (!checked) {
      this.oidcModel.update((m) => ({
        ...m,
        admin_group_claim: "",
        admin_group: "",
        user_group_claim: "",
        user_group: "",
        restrict_to_groups: false,
      }));
    }
  }

  /** Persist OIDC enable/disable once the checkbox value has been applied. */
  onEnabledToggle(event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    this.oidcModel.update((m) => ({ ...m, enabled: checked }));
    queueMicrotask(() => this.save());
  }

  /**
   * Run a live connectivity test against the OIDC provider using the current
   * (possibly unsaved) form values, without persisting anything.
   */
  testConnection(): void {
    this.error.set(null);
    this.testResult.set(null);
    this.testing.set(true);

    const payload = this.oidcForm().value() as OidcAdminSettings;
    this.oidc.testConnection(payload).subscribe({
      next: (result) => {
        this.testResult.set(result);
        this.testing.set(false);
      },
      error: (err) => {
        this.error.set(err?.error?.detail ?? this.translate.instant("OIDC.ERR_TEST"));
        this.testing.set(false);
      },
    });
  }
}
