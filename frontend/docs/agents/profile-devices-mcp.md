# Profile, Devices and MCP

Read this before changing `/profile`'s tabs, the Devices list or the MCP tokens.

## Profile — Devices (`src/components/profile/devices-*.tsx`, ADR-0019)

The owner: "a lost of devices connected and a section to revoke the access,
this must be displayed in a new tab inside user profile". `/profile` is three
`Tabs` (`variant="line"`, `PROFILE_TABS`): "Profile" (today's content, the
edit form and the [GitHub restore notice](auth-and-sign-in.md#profile--github-restore-and-membership-srccomponentsprofile-adr-0024)), "MCP" (see [Profile — MCP](#profile--mcp-srccomponentsmcp-profilemcp-tabtsx-prd-0023-adr-0028)) and
"Devices". `?tab=devices` (the Account hub's "Devices") and
`?tab=mcp` open their tab once, through a lazy `useState`; switching tabs is
local state. **Not gated** (owner: "Gate nothing") — no `FeatureKey`, no
`FeatureGate`, no `useHasFeature`.

- `DevicesTab` / `DeviceRow` / `devices-copy.ts` are the ui-designer's
  presentational components; `ProfileDevices` in `profile-page.tsx` wires
  them, and Radix unmounting the inactive tab is what fetches the list only on
  first open. Hooks in `hooks/use-sessions.ts`: `useSessions` (key
  `["sessions"]`, `SESSIONS_QUERY_KEY`, server order kept: active by last use,
  then ended within 30 days), `useRevokeSession`, `useRevokeOtherSessions`;
  both invalidate on success and toast
  `rateLimitNotice(error) ?? "Failed to revoke device"`.
- A row: name (h3), "This device" on the current one, status in words
  (Active / Signed out / Revoked / Expired), Client, How it signed in, IP
  address (last, plus "Signed in from <ip>"), Granted, Last used ("Never"),
  then Expires (active) or Ended (`ended_at ?? expires_at`). An MCP
  connection (`client_type: "mcp"`) wears the plug icon (`McpIcon`), its
  scope chip (`McpScopeChip`, `[data-slot="mcp-scope"][data-scope]`), "MCP
  token" as how it signed in, "AI app (MCP)" as Client (the server says
  "Unknown device": no user agent; `sessionClientLabel`), and while active
  "Ends if unused" with a date and no time (`formatSessionDate`: Postgres
  `expires_at` can trail the real end, held in Redis, by up to a day); its
  Revoke confirm says the app loses access (`revokeMcpBody`). Web rows are
  unchanged. CLI rows (`client_type: "cli"`) are history since ADR-0028: no
  CLI signs in any more, but a row keeps its terminal icon and its
  `cli_browser` / `cli_device` / `cli_legacy` method labels, so the ended
  list still reads. "Sign out all other devices" names MCP connections
  (it ends them too). Hooks:
  `li[data-slot="device-row"][data-session-id][data-status][data-current]`,
  `[data-slot="device-status"]`, `[data-slot="this-device"]`,
  `ul[data-slot="active-devices"|"ended-devices"]`,
  `[data-slot="sign-out-others"]`.
- Every action is behind a `ConfirmDialog`: "Revoke" → "Revoke access";
  the CURRENT row's "Sign out" → "Sign out" → `DELETE /users/me/sessions/{id}`
  (the server clears both cookies) → `window.location.assign("/login")` —
  NOT `useAuth().logout`, which goes to `/`. "Sign out all other devices" →
  `POST /users/me/sessions/revoke-others`, `aria-disabled` (still focusable,
  described by "No other device is signed in.") when nothing else is active.
- Name clashes for e2e (substring match): "Sign out" is inside "Sign out all
  other devices"; "Revoke" inside "Revoke access"; "Active" is the h2 and
  every badge; a web row's name equals its client label. Use `exact: true`,
  the data hooks, and scope confirms to `getByRole("alertdialog")`.
- **Below md** the tab is the Devices board (see [Phone](#phone)
  below and the [account area](phone-shell.md#the-account-area)): `?tab=` is read live and the switch is three links; a card
  shows the name, "This device" (or an MCP row's scope pill), how it signed
  in, IP address, Last used (relative) and Expires (an MCP row: "Ends if
  unused"); each action confirms in a `PhoneConfirmSheet`
  (an `alertdialog` too, so the scoping above holds); zero other devices
  shows "No other device is signed in." instead of the button. The same
  hooks and calls.

## Profile — MCP (`src/components/mcp/`, `profile/mcp-tab.tsx`, PRD 0023, ADR-0028)

The owner: "this configuration will be moved to user profile in a new tab
called MCP just between profile and devices"; "generate the full
configuration to add the mcp". **Not gated** (ADR-0028: "mcp will be
released to everyone, no beta gated") — no `FeatureKey`, no `FeatureGate`,
no nav `feature`.

- Data: `services.sessions.createMcpToken({name, scope})` →
  `POST /users/me/mcp-tokens` (201 `McpTokenCreated`, the ONLY answer that
  carries `token`); the connections are the `mcp` rows of `useSessions()`
  (`activeMcpSessions`), revoked with `useRevokeSession` like any device.
  `useCreateMcpToken` (`gcTime: 0`, invalidates `SESSIONS_QUERY_KEY`, no
  toast) keeps the token in the mutation's state while shown; closing the
  dialog/sheet calls `reset()`. The token is never cached in a query, stored,
  logged or fetched again. A refusal is said once inside the dialog:
  `mcpCreateErrorMessage` (`rateLimitNotice`, else the code's message or the
  server's `detail` verbatim, else `mcpCreate.failed`).
- Desktop: `ProfileMcp` (`profile-page.tsx`, mounted only while the tab is
  open) wires `McpTab`: title, "How MCP works" → `/mcp`, the server address
  with Copy, New token, Active rows (name, scope chip, Created, Last used —
  relative within a week, Created/Ends dates only —, IP address, Ends if
  unused, Revoke behind a `ConfirmDialog` "Revoke token") or the empty state.
  One `Dialog` (`[data-slot="mcp-dialog"][data-step=create|result]`): the
  create form (`McpCreateForm`: Name prefilled "MCP connection", max 100 with
  a counter; `McpScopePicker`: Read only / Read and write (preselected,
  Recommended) / Full access → `["read"]`, `["read","write"]`,
  `["read","write","delete"]`), then the result (`McpTokenResult`: the token
  once with the "shown once" warning and Copy, then a line tab per app and
  its configuration with Copy). An outside press never closes the result;
  Escape and Done do; nothing closes while creating. No scope edit: a wider
  scope is a new token.
- Phone: `McpScreen` (`phone/screens/mcp-screen.tsx`) wires `McpScreenView`:
  0023/Main with connections, 0023/McpEmpty whole without one; one
  `PhoneSheetFrame` is McpCreate then McpToken (`initialFocus` on the title,
  `keepOnScrim` on the result); Revoke confirms in a `PhoneConfirmSheet`
  (`confirm-revoke-mcp`). The Profile sections nav is three links (Profile |
  MCP | Devices); the Account hub has an "MCP" row → `/profile?tab=mcp`.
- `buildMcpConfigs(endpoint, token, {layout, otherWords})` writes, token
  filled in, for Claude Code (`claude mcp add --transport http --scope user`),
  Claude Desktop (`npx -y mcp-remote` with the bearer in `env`), Cursor
  (`~/.cursor/mcp.json`), VS Code (user `mcp.json`, `type: "http"`), Codex
  CLI (`~/.codex/config.toml`, `http_headers`), Gemini CLI (`httpUrl`) and
  Other (the address and the header): user settings only, never a project
  file. `wide` is DeskToken's line breaks, `narrow` McpToken's.
- Hooks: `[data-slot="mcp-tab"][data-state]`, `mcp-new-token`,
  `mcp-empty(-create)`, `mcp-address`, `mcp-connections`,
  `mcp-row[data-session-id]`, `mcp-scope[data-scope]`, `mcp-token-value`,
  `mcp-clients [data-client]`, `mcp-config[data-client][data-kind]`,
  `mcp-config-where`; actions `create-mcp-token`, `copy-token`,
  `copy-config`, `copy-address`, `mcp-token-done`; radios
  `[data-scope][data-scope-names]` (check them with `.check()` or a click:
  arrow keys never check a Radix radio). Tests and examples use the fake
  token `applika_mcp_fake_` + padding (gitleaks allowlist).

## Phone

- **Profile / MCP / Devices** are one screen: `?tab=mcp|devices` is read
  on every render (`useSearchParams`), the "Profile sections" nav is three
  links (`/profile`, `/profile?tab=mcp`, `/profile?tab=devices`, the current one
  `aria-current="page"`) whose plain tap `pushState`s (Back returns), the
  other section's nav takes focus. Crossing md lands on the URL's tab
  (the desktop's own tab switch writes no URL, as today). Edit (top bar)
  swaps in today's `UserProfileEditForm`; "Delete your account" opens
  today's typed confirmation in place. Devices: Sign out (this device),
  Revoke and Sign out all other devices each confirm in a
  `PhoneConfirmSheet`; Sign out still leaves with
  `window.location.assign("/login")`; Ended shows open.
- Hooks: `data-slot` `phone-profile` (`data-editing`), `profile-sections`,
  `profile-badges` (`li[data-badge][data-earned]`), `github-restore-card`,
  `delete-account`, `phone-devices`, `device-row`
  (`[data-session-id][data-status][data-current]`, cards and ended rows),
  `device-action`, `device-last-ip`, `sign-out-others`,
  `no-other-devices`; `data-action` `edit-profile`,
  `github-restore`, `open-delete-account`, `delete-account`,
  `confirm-sign-out`, `confirm-revoke`, `confirm-sign-out-others`.
