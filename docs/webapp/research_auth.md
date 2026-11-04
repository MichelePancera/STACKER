# Research: login, repo access and sessions for the hosted web app

Topic: "Log in with GitHub" and repo access (GitHub App vs OAuth App), Forgejo (and Codeberg), a repo-host interface that hides GitHub vs Forgejo (GitLab later), and session management for our own app.

Written 2026-10-03. I read the code at `C:/Users/ACER/stack-agents-michele` (master, 460e403) and changed nothing. I made no model calls. The only network calls were public documentation fetches, plus three unauthenticated public reads of Codeberg (`/.well-known/openid-configuration`, `/api/v1/version`, `/swagger.v1.json`).

Labels used below:
- **Fact**: read in the code (file:line given) or in an official document (source number given; the full list with URLs is in section 12).
- **Measured**: I observed it myself today with a public request.
- **ESTIMATE / PROPOSAL**: my own reasoning or design. It is not a fact.
- **UNVERIFIED**: I could not confirm it from an official source.

No docs.github.com, forgejo.org or Codeberg page I fetched showed a "last updated" date, so none is quoted. Forgejo's docs say which version they describe: v16.0, with v16.0.5 the latest patch [F1][F2].

---

## 0. Bottom line (plain words)

1. **Keep D7: a GitHub App is the right choice, not an OAuth App.** GitHub itself says GitHub Apps "are preferred". They have three advantages:
   - The teacher, or an organisation owner like IDEMS, chooses *which* repositories the app may touch.
   - Permissions are narrow, for example "contents: write, pull requests: write, issues: write" instead of the all-or-nothing `repo` scope.
   - Tokens are short-lived: 8 hours for a user token, 1 hour for an installation token [G1][G2][G4].
2. **Act as the user, not as the app.** For every action a person asks for (commit, open a PR, file an issue, merge), use the **user access token**. GitHub's own best practice says: "if your GitHub App takes an action on behalf of a user, it should always use a user access token instead of an installation access token" [G10]. History then shows the teacher's avatar with the app's badge [G7]. An installation token works too, but it attributes everything to the app (a "bot"), and the record would no longer say who did what.
3. **IDEMS installs once.** An org owner installs the app on the org and picks the repos. Each IDEMS teacher then just logs in. Each teacher's token reaches only the repos that are both in that installation and open to that teacher [G2][G7]. Teachers who are not owners can only *request* the install [G8].
4. **Webhooks are optional for v1.** GitHub allows turning them off [G12]. I propose v1 checks the user's installations when it needs to (`GET /user/installations`, which GitHub recommends calling regularly [G10]). Webhooks can be added later for "the app was uninstalled / access revoked" [G13].
5. **The `gh` CLI leaves the server path.** All 25 `gh` calls in `agents/question_bank.py` map to plain REST calls with the user's token. No GraphQL is needed (table in section 2.9). Git push and fetch keep using the `git` program, with the token passed through the environment, never through the command line (section 2.8).
6. **Forgejo is workable but weaker.** It is the authorization code flow with PKCE, plus OpenID Connect and refresh tokens [F1]. These were measured on Codeberg today. Three gaps:
   - **OAuth tokens have no scopes.** They can do anything the user can do [F1]. The alternative is a repo-scoped personal token the user pastes in [F2].
   - **There are no sub-issues** [F4] (measured).
   - **Every self-hosted Forgejo instance needs its own client registration.** There is no dynamic registration endpoint on Codeberg (measured).
7. **Codeberg is not a good home for paying teachers' banks.** Its Terms of Use allow private repos only for free-software needs or "really small & personal stuff". They also forbid sharing "projects that mostly consist of code written by 'generative AI'-tools" [F5]. Supporting Forgejo still makes sense: self-hosted instances, or a Forgejo we run ourselves.
8. **Sessions: a server-side session behind an opaque cookie, not JWTs in the browser.** This is the "backend for frontend" pattern, now IETF Best Current Practice RFC 10017 (August 2026) [S3]. All GitHub, Forgejo and model tokens stay on the server, encrypted, which also fits D8. The cookie is `__Host-`, `HttpOnly`, `Secure`, `SameSite=Strict`, with a CSRF header check on every state-changing request [S1][S2][S3].
9. **Keep identity separate from repo connection, in the data model too.** One "Log in with GitHub" click produces two records: who you are (GitHub's numeric user id) and a repo connection (encrypted user and refresh tokens, plus installations). Later logins (Forgejo, possibly Google or email) only add identities. Repo connections are added per host.

---

## 1. What the code does today (ground truth)

| Fact | Where |
|---|---|
| Every git and `gh` call goes through one helper, `_run()`, which calls `subprocess.run(args, cwd=cwd, ...)` with no `env=` and no `timeout=`. So it uses whatever `gh auth login` and git credential helper the server machine has. | `agents/question_bank.py:636` |
| **On failure, `_run()` puts the full command line into the exception text**: `RuntimeError(f"Command failed: {' '.join(args)}\n{stderr}")`. That text reaches the UI as a crash message. **A token placed in `args` would be shown to the user and logged.** | `agents/question_bank.py:640` |
| 25 `gh` call sites, all in one file: PR list/create/edit/view/merge/close, issue create (with `--parent`)/view (with `parent,subIssues`)/list/edit/comment/close/reopen. | `agents/question_bank.py:1152, 1373, 1408, 1463, 1467, 1481, 1525-1546, 1699, 1925, 1993, 1998, 2061, 2085, 2348, 2354` |
| Pushes to a session branch | `question_bank.py:1917, 1982`; branch delete `:2115` |
| **Admin tools push straight to `main`** from a scratch clone, with a hard-set commit identity "Concierge / concierge@stack-agents.local" | `question_bank.py:2178-2181, 2226, 2290`; `merge_branch_to_main` `:2325` |
| Human-edit saves go through the same commit/push/PR path | `agents/human_edit.py:348-372` |
| The module's docstring states the reason for using `gh`: "`gh` [is] already installed and … already authenticated as Michele on this machine" | `question_bank.py:21-26` |
| The bank's default branch must be `main` (`origin/main` is used throughout) | README:144 |
| The single-user grounding file (`ground_single_user.md`, B1-B9) already notes that all git and gh work runs as the server's OS user, and that the repo-host interface must cover PRs and issues, not just login and clone. | `ground_single_user.md` §B |

None of these were changed.

---

## 2. GitHub

### 2.1 GitHub App vs OAuth App vs pasted token

| | **GitHub App** (D7) | **OAuth App** | **Fine-grained PAT pasted by the user** |
|---|---|---|---|
| Which repos | The installer picks "All" or "Only select repositories", and can change it later [G8][G9] | "all resources the authorizing user can access" [G1] | The user picks repos when creating it (UNVERIFIED detail; not researched) |
| Permission granularity | Fine-grained per area (Contents, Pull requests, Issues, Metadata …) [G1][G11] | Broad scopes: reading contents needs `repo`, "which would also let the app edit the repository contents and settings" [G4] | Fine-grained |
| Token life | User token 8 h plus a refresh token of 6 months. Installation token 1 h [G2][G3][G5] | Long-lived by default; can be set to expire after 8 h with refresh [G1] | Set by the user |
| Attribution | User token: "the user's avatar … along with the app's identicon badge" [G7]. Installation token: "attributed to the app" [G6] | Shown as the user; nothing marks the app [G4] | The user |
| Org adoption | Owner installs once; members can request [G8] | New orgs have **OAuth app access restrictions on by default**: "members … cannot authorize OAuth app access to organization resources" until an owner approves [G14] | Org policy may require PAT approval (UNVERIFIED) |
| Rate limit | Installation tokens scale from 5,000/h by +50/h per repo and per user (beyond 20 each), capped at 12,500/h. User tokens: 5,000/h per user [G15] | 5,000/h per user [G15] | 5,000/h |
| Teacher experience | One click: "Log in with GitHub", then "choose repos" | One click, but the consent screen asks for all private repos | Poor: settings pages, expiry dates, copy-paste |

**Recommendation: GitHub App**, as decided in D7. Keep the pasted fine-grained PAT only as a self-host/developer fallback, if at all. An OAuth App has nothing over the GitHub App for this product.

### 2.2 The three ways a GitHub App authenticates [G16]

1. **As the app**: a JWT signed RS256 with the app's private key, `exp` at most 10 minutes ahead, `iat` set 60 s in the past for clock drift, `iss` = client ID [G17]. Used only to mint installation tokens or list installations.
2. **As an installation**: `POST /app/installations/{id}/access_tokens`. The token lasts 1 hour. It can be narrowed to some `repositories`/`repository_ids` (up to 500) and to fewer `permissions` [G5][G18].
3. **On behalf of a user**: the web flow at `https://github.com/login/oauth/authorize`, then `POST https://github.com/login/oauth/access_token` [G2]:
   - Parameters: `client_id`, `redirect_uri` (exact match to one of up to 10 callback URLs [G19]), `state`, and PKCE `code_challenge` with `code_challenge_method=S256`. GitHub "strongly recommends" these [G2].
   - PKCE has been supported since 2025-07-14 and is recommended but not required [G20].
   - The token exchange **needs the `client_secret`** [G2], so the exchange must run on our server. That is fine, since we are a confidential client.
   - The response carries `access_token` (`ghu_…`), `expires_in` = 28800 (8 h), `refresh_token` (`ghr_…`) and `refresh_token_expires_in` = 15897600 (6 months). `scope` is always empty [G2][G21].
   - **What a user token can reach** is limited by three things at once. GitHub says: "The app can only access resources that the user has access to", "…that it has permission to access", and "…in an account where it is installed" [G7].

### 2.3 Expiry and refresh: a design trap

- Refresh: `POST https://github.com/login/oauth/access_token` with `grant_type=refresh_token`, `refresh_token`, `client_id` and `client_secret`. **"Once you use a refresh token, that refresh token and the old user access token will no longer work."** [G3]
- Expiry is on by default ("Expire user authorization tokens" [G22]). GitHub recommends keeping it on [G3].
- **Consequence for our architecture (PROPOSAL).** `ground_single_user.md` §3 recommends several worker processes, each running many runs. Refresh tokens are single-use, so two workers refreshing the same user's token at the same moment would leave one of them holding a dead token, and the user would appear logged out at random. Two fixes:
  - Serialise refreshes per user with a database row lock: the first refresher writes the new pair, the others re-read it.
  - Or route all refreshes through one small "token broker" in the API process.
- Also refresh early: when the token has less than about 10 minutes left before a git or REST call. A sitting can last hours (the run thread waits for the user, `ui_bridge.py:95` per the grounding file), so a token that was valid at the start can expire mid-run.
- When the refresh token itself expires (6 months) or is revoked (`401 Bad Credentials` [G2]), the user sees a plain message: "Please reconnect GitHub". Nothing else breaks.

### 2.4 Permissions to request (the minimum this code needs)

Each code path (section 1) mapped to the GitHub permission the matching REST endpoint lists [G11]:

| Code needs | Endpoint | GitHub App permission |
|---|---|---|
| clone, fetch, push branches, delete a branch, push to `main` (admin tools) | git over HTTPS; `DELETE /repos/{o}/{r}/git/refs/{ref}` | **Contents: read & write** [G11][G23] |
| merge a PR (`gh pr merge`) | `PUT /repos/{o}/{r}/pulls/{n}/merge` | **Contents: write** (listed under Contents, not Pull requests) [G11] |
| list/create/edit PRs, find a PR by branch | `GET/POST /repos/{o}/{r}/pulls`, `PATCH …/pulls/{n}` | **Pull requests: read & write** [G11] |
| create/view/edit/close/comment on issues, sub-issues | `POST/PATCH /repos/{o}/{r}/issues…`, `…/issues/{n}/comments`, `…/sub_issues`, `…/sub_issue`, `GET …/parent` | **Issues: read & write** [G11] |
| repo info, list a user's installation repos | `GET /repos/{o}/{r}`, `GET /user/installations/{id}/repositories` | **Metadata: read** [G11] |
| (optional) the user's email for commit identity | `GET /user/emails` | Account permission **Email addresses: read** [G11]. Not needed if we use the no-reply address (section 2.10). |
| (later, D11 "create a bank for me") | `POST /user/repos`, `POST /orgs/{org}/repos`, `POST …/generate` from a template | Listed with write access. The page extraction named the permission "Repository creation". **UNVERIFIED** which permission name GitHub shows in the app settings (historically "Administration"). Leave it out of v1. |
| **Do not request** | Workflows | Needed only to change `.github/workflows` files [G23]. The pipeline never does. |

If we add a permission later, every installation's owner is asked to approve it, and until they do, "their installation will continue to use the old permissions" [G23]. **Ask for the full v1 set at launch**, so IDEMS-style org owners approve once.

The app must be registered with "Where can this GitHub App be installed? → **Any account**" so outside teachers and orgs can install it [G22][G24]. Its install link is `https://github.com/apps/<slug>/installations/new?state=…` [G24].

### 2.5 Repository selection, personal and org installs (the IDEMS case)

- **A teacher with a personal repo.** They log in (authorize). If the app is not installed on their account, the UI sends them to the install link, where they choose "Only select repositories" [G8].
  - GitHub can chain the two steps with "Request user authorization (OAuth) during installation" [G2][G22].
  - Authorizing and installing are separate acts: "You can install a GitHub App without authorizing the app. Similarly, you can authorize the app without installing the app." [G25]
- **An org such as IDEMS.** Only an org owner can install. A member or outside collaborator who picks the org "will send a notification to the organization owner" instead [G8]. Once installed, every IDEMS teacher who logs in sees the installed repos they personally have access to (the intersection in [G7]). Changing the repo list later: the org's app settings, "Only select repositories", then Save [G9].
- **Setup URL warning.** After an install, GitHub sends the browser to our Setup URL with `installation_id`. GitHub warns: "Bad actors can hit this URL with a spoofed `installation_id`. Therefore, you should not rely on the validity of the `installation_id` parameter." Instead, confirm it through the user's token (`GET /user/installations`) [G26].
- **Listing banks a user can pick** (replaces `question_banks.json`, B4 in the grounding file): `GET /user/installations`, then `GET /user/installations/{id}/repositories` [G2][G11]. GitHub recommends re-checking these regularly so a user who leaves an org loses access [G10].
- **Plain words for the teacher (PROPOSAL):** "Choose which of your GitHub folders of questions this app may open." Not "install a GitHub App on repositories".

### 2.6 Webhooks: needed or not?

- Optional: "If your GitHub App does not need to respond to webhooks or will only be used for authentication, you can turn off the webhook function" [G12].
- What they would give us:
  - `github_app_authorization` (a user revoked authorization; every app receives it and cannot unsubscribe) [G13].
  - `installation` (created, deleted, suspend, unsuspend, new_permissions_accepted) and `installation_repositories` (added/removed) [G13].
  - PR and issue events, for when someone merges or comments on GitHub directly.
- **Recommendation for v1: webhooks off.** The app already reads state fresh on demand (the "stateless, fetch fresh" principle in `question_bank.py:1440-1460`), and a revoked token shows up as a 401 on the next call.
- **Turn them on later** if we need instant "this bank is no longer available" updates, or to show "someone merged this PR on GitHub" live. Then set a webhook secret and verify signatures [G12][G10]. The cost is a public HTTPS endpoint and signature checks.

### 2.7 Rate limits

- User token: 5,000 requests/hour **per user** (15,000 on Enterprise Cloud) [G15]. ESTIMATE: one sitting makes tens of REST calls (PR list on each Concierge listing, create/update/merge), far below the limit.
- Secondary limits apply to everyone [G15]:
  - "No more than 100 concurrent requests"
  - "No more than 900 points per minute" per endpoint
  - "No more than 80 content-generating requests per minute and no more than 500 … per hour"

  The content limit is per user token, so it is not a shared bottleneck. Keep the existing retry/backoff (`question_bank.py:635-643` already retries transient git errors). Add `Retry-After` handling for 403/429 from the REST API.
- Installation tokens: 5,000/h base, scaling to 12,500/h [G15]. Only relevant if we use them for background work.

### 2.8 How git push works with a token

- **Installation token (documented):** "use the installation access token as the HTTP password … `git clone https://x-access-token:TOKEN@github.com/owner/repo.git`". It needs the Contents permission [G6].
- **User token (`ghu_`) as a git password: UNVERIFIED in GitHub's official docs.** I found no docs.github.com page that says it. GitHub's general page says HTTPS git needs "a personal access token" and does not mention `ghu_` [G21]. It is widely used in practice, but **test it before building on it** (a 10-minute check with a test app). If it failed, the fallback would be an installation token narrowed to that one repo [G5]. That would attribute the push to the app, though the PR could still be opened with the user token.
- **How to pass the token without leaking it (PROPOSAL, from the git docs):**
  - **Never in argv and never in the remote URL.** `_run()` prints argv on failure (`question_bank.py:640`). A URL with a token gets written to `.git/config`. Command lines are also visible to other processes on the host.
  - **Use environment-only git config:** `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=http.https://github.com/.extraHeader`, `GIT_CONFIG_VALUE_0=Authorization: Basic <base64("x-access-token:"+token)>`. "If `GIT_CONFIG_COUNT` is set … all environment pairs … will be added to the process's runtime configuration" [S7]. `http.extraHeader` means "Pass an additional HTTP header when communicating with a server" [S7]. (The Basic-auth header shape is what the `x-access-token:TOKEN` URL form sends, so the header form is UNVERIFIED but equivalent.) A small `GIT_ASKPASS` script is an equal alternative: "Git … will call this program … and read the password from its STDOUT" [S6].
  - **Shut out the server's own credentials:** `GIT_TERMINAL_PROMPT=0` ("git will not prompt on the terminal") [S6]. Add the config pair `credential.helper=` (empty): "If credential.helper is configured to the empty string, this resets the helper list to empty" [S8]. Optionally `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1`, so the machine's `~/.gitconfig` is never read [S6].
  - Add `timeout=` to `subprocess.run`, and kill the process on Stop (grounding file B1).
- **Short-term bridge if `gh` stays for a while:** `gh` reads `GH_TOKEN`, which "takes precedence over previously stored credentials". `GH_CONFIG_DIR` points it at an empty directory, and `GH_PROMPT_DISABLED` stops prompts [S9]. Inject them per call with `env=`. This is still GitHub-only, so it is a bridge, not the target.

### 2.9 What each `gh` call becomes (REST with the user token)

| Code (`agents/question_bank.py`) | `gh` today | REST (GitHub) | Forgejo equivalent (checked against Codeberg's OpenAPI, measured) |
|---|---|---|---|
| `:1152, 1373, 1467` | `gh pr list --state open --json headRefName,title,url[,body]` | `GET /repos/{o}/{r}/pulls?state=open` (`head.ref`, `title`, `html_url`, `body`) | `GET /repos/{o}/{r}/pulls?state=open` |
| `:1699, 2348` | `gh pr view <branch> --json url,state` | `GET /repos/{o}/{r}/pulls?head={owner}:{branch}&state=all` | `GET /repos/{o}/{r}/pulls/{base}/{head}` |
| `:1925, 1993` | `gh pr create --title --body --head` | `POST /repos/{o}/{r}/pulls` {title, body, head, base:"main"} | `POST /repos/{o}/{r}/pulls` (`base, head, title, body`) |
| `:1998` | `gh pr edit --title --body` | `PATCH /repos/{o}/{r}/pulls/{n}` | `PATCH /repos/{o}/{r}/pulls/{index}` |
| `:2061, 2354` | `gh pr merge --merge --delete-branch` | `PUT …/pulls/{n}/merge` {merge_method:"merge"}, then `DELETE …/git/refs/heads/{branch}` | `POST …/pulls/{index}/merge` {`Do`:"merge", `delete_branch_after_merge`:true} |
| `:2085` | `gh pr close` | `PATCH …/pulls/{n}` {state:"closed"} | `PATCH …/pulls/{index}` {state:"closed"} (UNVERIFIED field name on PR edit) |
| `:1408` | `gh issue create [--parent N]` | `POST …/issues`, then `POST …/issues/{N}/sub_issues` {sub_issue_id} [G11] | `POST …/issues`. **No sub-issues**: the closest is `…/issues/{index}/dependencies` / `…/blocks` |
| `:1463` | `gh issue view --json …,parent,subIssues` | `GET …/issues/{n}`, `GET …/issues/{n}/parent`, `GET …/issues/{n}/sub_issues` [G11] | `GET …/issues/{index}`; dependencies/blocks instead of parent and children |
| `:1481` | `gh issue list --state open` | `GET …/issues?state=open` (filter out PRs: GitHub returns PRs in this list, UNVERIFIED wording) | `GET …/issues?state=open&type=issues` (UNVERIFIED param) |
| `:1525-1546` | `gh issue edit/comment/close/reopen [--parent/--remove-parent]` | `PATCH …/issues/{n}` {title, body, state}; `POST …/comments`; sub-issue add/remove | `PATCH …/issues/{index}` (`title, body, state`); `POST …/comments` |

**No GraphQL is needed.** Every operation has a REST endpoint on both hosts. GitHub's REST uses `Authorization: Bearer <token>` [G6]. Forgejo accepts `Authorization: Bearer …` for OAuth2 tokens and `Authorization: token …` for personal tokens [F3].

**Options for the client code:**
- **(a) Thin REST client per host on `httpx`/`requests` (recommended).** It is about 12 operations, adds no dependency, and lets the GitHub and Forgejo classes look alike.
- (b) PyGithub plus a separate Forgejo client: more dependencies, two different styles.
- (c) Keep `gh` with an injected `GH_TOKEN` (section 2.8): fastest to ship, but GitHub-only, a process per call, and a CLI binary in the server image.

### 2.10 Who the commits say made them

- **Today:** commits carry the clone's or global `user.name`/`user.email`, or "Concierge" for scratch clones (`question_bank.py:2180-2181`). Hosted, that would be the server's identity for every user (grounding file B3).
- **PROPOSAL:** set the author per call (`-c user.name=…` / `user.email=…`, or `GIT_AUTHOR_*` and `GIT_COMMITTER_*` environment variables) from the logged-in identity. Use GitHub's ID-based no-reply address `ID+USERNAME@users.noreply.github.com`, which keeps the commit linked to the account even after a username change [G27]. That needs no Email permission, since the numeric ID and login come from the identity record.
- Mark agent-made commits with a `Co-authored-by:` trailer naming the app. That convention is UNVERIFIED as an official GitHub rendering for bot names, though GitHub documents it for people.
- Forgejo's no-reply address format is set per instance: **UNVERIFIED**.

---

## 3. Forgejo (and Codeberg)

### 3.1 Forgejo as an OAuth2 / OpenID Connect provider

- **Grants:** "At the moment, Forgejo only supports the **Authorization Code Grant** standard with additional support for … PKCE … [and] OpenID Connect" [F1]. It supports confidential and public clients [F1].
- **Endpoints** [F1], all confirmed on Codeberg's discovery document (measured 2026-10-03):

  | Purpose | Endpoint |
  |---|---|
  | Discovery | `/.well-known/openid-configuration` |
  | Authorization | `/login/oauth/authorize` |
  | Token | `/login/oauth/access_token` |
  | User info | `/login/oauth/userinfo` |
  | Keys | `/login/oauth/keys` |

  Codeberg's discovery document also lists `grant_types_supported: ["authorization_code","refresh_token"]`, `code_challenge_methods_supported: ["plain","S256"]`, `scopes_supported: ["openid","profile","email","groups"]`, and an `introspection_endpoint`.
- **Token life:** the documented example response shows `"expires_in": 3600` with a `refresh_token` [F1]. The server-side defaults for refresh-token lifetime and rotation (`[oauth2]` settings) are **UNVERIFIED**: the config cheat sheet I fetched did not show them [F6].
- **Scopes: none for repo access.** "Third-party applications obtaining a token for a user via such an application will have administrative rights. OAuth2 scopes are not yet implemented." and "Scopes are not implemented for OAuth2 tokens and they can be used to execute any actions on behalf of the user, not just Git-related actions." [F1]
  - The first sentence's exact context (all OAuth apps or admin-registered ones) is ambiguous on the page. Treat **every Forgejo OAuth token as full account access**.
  - This is much weaker than a GitHub App: the token reaches every repo the user can reach, not just the bank.
- **Registering our app:** per user (`/user/settings/applications`) or per instance by an admin (`/admin/applications`) [F1].
  - **Codeberg (measured) has no `registration_endpoint`** in its discovery document, so there is no dynamic client registration. Every Forgejo instance a user wants to use needs a client ID and secret registered there, by us or by that instance's admin, and stored per instance on our side.
- **Git over HTTPS with an OAuth token:** Forgejo comes "pre-configured server side" for "Git Credential Manager" and "git-credential-oauth" [F1]. That implies OAuth access tokens are accepted as git passwords. The exact username to send is **UNVERIFIED** (GitLab documents `oauth2` [L1]; for Forgejo I found no official statement).

### 3.2 Forgejo personal access tokens: the least-privilege alternative

- Scopes include `read:repository`/`write:repository` and `read:issue`/`write:issue`. `write:repository` covers "Updating repository files, creating pull requests". The issue scopes cover issues and comments [F2].
- **A token can be limited to "Specific repositories"**: "Access tokens created with the 'Specific repositories' option will be limited to the repositories selected", with only the four repository and issue permissions allowed [F2]. (Version this appeared in: UNVERIFIED; it is in the v16 docs.)
- The API accepts `Authorization: token …` for these tokens [F3]. Git over HTTPS takes the token as the password: this is stated by Fedora's Forgejo instance docs [F7], but **not on forgejo.org itself** (UNVERIFIED there).
- **Options for Forgejo repo connection:**
  - **(A) OAuth plus PKCE.** Smooth "Connect Forgejo" click, but full-account access, and a client registration per instance.
  - **(B) A pasted repo-scoped token.** Least privilege and no registration, but a worse experience: settings pages, copy-paste.
  - **(C) Both:** OAuth for the instances we registered, a pasted token for everything else.
  - **Recommendation: (C)**, with (A) used for login (OpenID Connect `openid` scope; identity key = issuer + `sub`) and for repo access only where the user accepts the broad access with a plain-words warning.

### 3.3 Forgejo API for repos, PRs and issues

Checked against Codeberg's live OpenAPI document (`/swagger.v1.json`, version `16.0.0-dev-753-6bcc6da0+gitea-1.22.0`; measured):
- PRs: list, create (`base, head, title, body`), get, edit, merge (`Do`, `delete_branch_after_merge`, …), and get-by-`{base}/{head}`.
- Issues: list, create, get, edit (`title, body, state`), delete, comments.
- `issues/{index}/dependencies` and `/blocks`.
- Branch delete, contents get/create/update/delete, "Modify multiple files", `/user`, `/user/repos`, `/repos/search`.
- **No path contains "sub_issue"**: Forgejo has no sub-issue hierarchy.
- Auth schemes in the spec: `AuthorizationHeaderToken` ("must be prepended with "token""), `BasicAuth`, and `X-FORGEJO-OTP` for 2FA with basic auth.
- Pagination uses `page`/`limit` with `Link` and `x-total-count` headers [F3].

### 3.4 Codeberg as the public Forgejo instance: a warning

Codeberg's Terms of Use (repo commit dated 2026-07-21 per the page) [F5]:
- **Public repos** must use a licence allowing any use, "including both commercial and non-commercial purposes" (§2(1)1).
- **Private repos** "are only allowed for things required for FLOSS projects … [or] really small & personal stuff … explicitly not as a personal cloud" (§2(1)2).
- **"You must not share projects that mostly consist of code written by 'generative AI'-tools (including services such as Claude, OpenAI Codex)."** (§2(1)7; the banner says "LLM-generated content is being restricted.")

STACK question XML written by our agents could plausibly fall under that clause. Whether question XML counts as "code" is a judgement for Codeberg, not for us: UNVERIFIED. A teacher's private bank of exam questions is also not a free-software project.

**So:** do not present Codeberg as a place to keep banks for paying users. Codeberg *login* (identity only) is harmless. Forgejo support is still worth designing for:
- universities or ministries that self-host Forgejo;
- an option to **run our own Forgejo instance** for teachers with no GitHub account (PROPOSAL; that is a hosting and backup duty on us, see open questions).

---

## 4. GitLab, later (only enough to shape the interface)

- OAuth2: authorization code with PKCE, plain authorization code, and the device grant [L1]. Access tokens last 7200 s (2 h) and come with refresh tokens [L1].
- Git over HTTPS: `https://oauth2:<token>@host/…`. The docs say the username can be any string but recommend `oauth2` [L1].
- Scopes include `read_repository`/`write_repository` ("Git-over-HTTP"), `api` (complete read/write API) and `read_api` [L2]. Creating merge requests and issues through the REST API presumably needs `api`, so GitLab tokens would also be broad. That is inferred, UNVERIFIED.
- Terminology differs (merge request, project, group). The interface in section 5 should use neutral names ("review request", "bank").

---

## 5. The repo-host interface (PROPOSAL)

### 5.1 Shape

One `RepoHost` per (host kind, base URL). One `RepoConnection` per (user, host): the user's credentials. One `BankRef` per (connection, owner/repo, layout). Every git call and every REST call goes through these, so `agents/question_bank.py` never reads `gh` or the machine's git login again.

```python
class RepoHost(Protocol):
    kind: Literal["github", "forgejo", "gitlab"]
    capabilities: HostCapabilities      # sub_issues, repo_scoped_oauth, install_flow, ...

    # identity and access
    def current_user(self, conn) -> HostUser                    # stable id, login, display name, no-reply email
    def list_banks(self, conn) -> list[RepoRef]                 # GitHub: /user/installations(+/repositories); Forgejo: /user/repos
    def grant_access_url(self, conn) -> str | None              # GitHub: install link; Forgejo: None (token already broad / scoped)

    # git transport
    def git_env(self, conn, repo) -> dict[str, str]             # GIT_CONFIG_COUNT/extraHeader, prompt off, helper reset
    def commit_identity(self, conn) -> tuple[str, str]

    # review requests (PRs / MRs)
    def list_open_reviews(self, conn, repo) -> list[Review]     # head_branch, title, url, body
    def review_for_branch(self, conn, repo, branch) -> Review | None
    def open_review(self, conn, repo, head, title, body) -> Review
    def update_review(self, conn, repo, review, title, body) -> None
    def merge_review(self, conn, repo, review, delete_branch=True) -> None
    def close_review(self, conn, repo, review) -> None
    def delete_branch(self, conn, repo, branch) -> None

    # issues
    def create_issue(self, conn, repo, title, body, parent=None) -> Issue   # parent only if capabilities.sub_issues
    def get_issue(self, conn, repo, number) -> Issue                        # parent/children empty when unsupported
    def list_open_issues(self, conn, repo) -> list[Issue]
    def edit_issue(self, conn, repo, number, *, title=None, body=None, state=None, comment=None, parent=..., ) -> None

    # links shown to the teacher
    def web_url(self, repo, *, branch=None, review=None, issue=None) -> str
```

### 5.2 Rules that keep it honest

- **Capabilities are explicit.** `create_issue(parent=…)` on Forgejo raises a clear "this host has no sub-issues" error instead of silently dropping the parent. The Concierge tool schema hides `parent` when the bank's host lacks it.
  - **Repo-agnostic risk:** the Concierge prompt and tools currently assume sub-issues (`question_bank.py:1387-1410`, 1485-1533). Either degrade gracefully (a "Part of #N" line in the body, plus a Forgejo dependency) or accept that sub-issues are GitHub-only.
- **One `run_git(args, cwd, env)`** replaces `_run`'s git path. It adds `timeout=`, and an error message that **redacts argv and stderr** of anything token-shaped, as defence in depth even though tokens are never put in argv.
- **The credential is resolved per call from the session**, never from `os.environ`, and refreshed if close to expiry (section 2.3). This sits on the fail-closed `current_session()` the grounding file calls for (C6).
- **Bank layouts are separate from hosts.** The native or gitsync `layout` (CLAUDE.md) is a property of the bank, not of the host. `BankRef.layout` keeps flowing down as today.
- **Tests:** a `FakeRepoHost` in `tests/` replaces real `gh` and git remotes where the current tests use a real local repo. `tests/conftest.py` keeps `QUESTION_BANK_ROOT` (CLAUDE.md).

### 5.3 Where the admin tools fit (security)

`write_repo_file`, `delete_repo_file` and `merge_branch_to_main` push straight to `main` (`question_bank.py:2205, 2252, 2325`), gated only by the prompt (grounding file B8). Hosted, they would run with the **teacher's own token**. With D9 (uploaded files as agent context), text inside an upload could try to trigger them.

**PROPOSAL:** these tools need a confirmation button issued by the interface, not by the model, or they stay out of the hosted product. GitHub branch protection would not help when the teacher is the repo admin.

---

## 6. Sessions for our own app

### 6.1 Options

| | **Server-side session, opaque cookie** (recommended) | Stateless JWT in an HttpOnly cookie | JWT in browser storage plus `Authorization` header |
|---|---|---|---|
| Where tokens live | Server only, encrypted (fits D8: keys "never sent back to the browser") | Server only (JWT holds just the user id) | Server, but the JWT itself is readable by any script on the page |
| Log out, revoke, "log out everywhere" | Delete the row: immediate | Needs a deny-list, which means server state again | Same |
| CSRF exposure | Yes (cookie): needs a defence | Yes | No CSRF, but XSS can steal the token |
| Standard guidance | RFC 10017 (BCP 212, Aug 2026) BFF pattern: tokens stay server-side, cookie session [S3] | — | RFC 10017 explains the browser-held token risks [S3] |
| Fit with SSE event stream | `EventSource` sends same-origin cookies automatically | Same | `EventSource` cannot set headers, so it would need a token in the URL (worse) |

**Recommendation: server-side sessions.**
- **Session id:** at least 64 bits of entropy [S1]. Use a random 256-bit id (PROPOSAL); store only a hash of it in the database (PROPOSAL).
- **Cookie:** `__Host-session`, `Secure`, `HttpOnly`, `Path=/`, no `Domain`. RFC 10017 says: "MUST enable the Secure flag", "MUST enable the HttpOnly flag", "SHOULD enable the SameSite=Strict flag", path `/`, no `Domain`, and a prefix [S3]. OWASP gives the same list [S1].
- **SameSite=Strict works for a single-page app.** The HTML shell needs no login. All API and SSE calls are same-origin `fetch`es, so Strict cookies are sent. The OAuth callback is a top-level navigation coming from github.com, so it uses a separate short-lived **Lax** "login transaction" cookie holding `state`, the PKCE verifier and the return path. The session cookie is set when the callback finishes. (ESTIMATE/PROPOSAL; the cookie rules themselves are standard.)
- **New id at login** (prevents session fixation) [S1].
- **Logout deletes the session server-side** [S1]. "Disconnect GitHub" also revokes the grant: `DELETE /applications/{client_id}/grant` deletes the user's authorization for the app [G28]. The exact auth for that call (client id and secret) is UNVERIFIED from the page I read.
- **Timeouts are a product decision.** OWASP's typical figures (idle 15-30 min for low-risk apps, absolute 4-8 h) [S1] would make teachers log in daily. PROPOSAL: idle 7 days, absolute 30 days, plus **re-authentication for sensitive actions** (adding or changing an API key, connecting a repo, deleting). See open questions.
- **Starlette's built-in `SessionMiddleware` is a signed cookie: "readable but not modifiable"** [S5]. Fine for an opaque session id. **Never** put tokens or keys in it.

### 6.2 CSRF

RFC 10017: "The BFF MUST implement a proper CSRF defense". It accepts SameSite=Strict, CORS-based defence, or anti-forgery tokens [S3]. OWASP treats SameSite as defence in depth, not the only defence [S2]. PROPOSAL, layered:
1. Serve the React app and `/api` from **one origin**, so no CORS is needed. The API sets **no** CORS allow headers.
2. Every non-GET request must carry a custom header (e.g. `X-CSRF: 1`) plus a token tied to the session (signed double-submit). Browsers preflight custom headers, and cross-origin preflights fail without CORS [S2].
3. Check `Sec-Fetch-Site` (reject `cross-site`) and `Origin` on state-changing requests [S2].
4. GETs never change state. SSE `GET /api/runs/{id}/events` must check that **this session owns this run**. Missing that check (IDOR: reaching another user's object by changing its id) is a bigger risk than CSRF for a read stream.
5. **Login CSRF:** `state` bound to the pre-login cookie, plus PKCE. RFC 9700 allows relying on PKCE for CSRF protection once the server supports it, and calls PKCE "RECOMMENDED" for confidential clients [S4]. GitHub supports S256 [G20], Forgejo too [F1]. Use both `state` and PKCE.

### 6.3 Exact redirect matching

RFC 9700: authorization servers "MUST utilize exact string matching" for redirect URIs [S4]. GitHub allows up to 10 callback URLs and warns that wildcard matching lets attackers redirect codes [G19]. PROPOSAL: register exact URLs per environment (production, staging) and keep wildcard matching off.

---

## 7. Identity separate from repo connection

### 7.1 Data model (PROPOSAL)

```
users(id, display_name, created_at, ...)
identities(id, user_id, provider, issuer, subject, login, created_at)
    -- GitHub: provider='github', issuer='https://github.com', subject=<numeric user id> (never the login, which can change)
    -- Forgejo: issuer=<instance URL>, subject=<OIDC sub>
    -- unique (issuer, subject)
repo_connections(id, user_id, host_kind, host_base_url, host_account_id,
                 access_token_enc, refresh_token_enc, access_expires_at, refresh_expires_at,
                 token_kind,  -- 'github_app_user' | 'forgejo_oauth' | 'forgejo_pat' | ...
                 status)      -- 'ok' | 'needs_reconnect'
github_installations(id, connection_id, installation_id, account_login, account_type, last_checked_at)
banks(id, owner_user_or_workspace_id, connection_id, host_repo_id, owner, name, layout, added_at)
host_clients(id, host_kind, host_base_url, client_id, client_secret_enc)   -- one per Forgejo instance we registered on
sessions(id_hash, user_id, created_at, last_seen_at, absolute_expiry, reauth_at)
```

- **One click, two records.** "Log in with GitHub" gives an identity and a GitHub `repo_connection` from the same token. The identity stays even if the user later disconnects GitHub repo access, so they can still log in and see settings and usage.
- **No automatic account linking by email.** A second provider is linked only while the user is logged in ("Add a login method"). Matching on an email the provider asserts lets a different person's account on another host take over. PROPOSAL; standard practice, not checked against a source today.
- **Workspaces (D11):** `banks.owner` can later be a workspace. Connections stay per user, because tokens are personal. An IDEMS workspace's bank is used by each member through **their own** connection. That matches GitHub's model, where the user token is the intersection of user access and installation [G7].

### 7.2 Flows in plain words (PROPOSAL)

1. **First visit:** "Log in with GitHub". GitHub's consent screen opens, then the teacher returns to "Choose your question banks". If the app is not installed anywhere: "Give this app access to a GitHub folder of questions", which leads to GitHub's install page with "Only select repositories" pre-chosen.
2. **IDEMS teacher:** logs in and sees the IDEMS banks immediately (the owner installed the app once). A bank they cannot see means one of two things: (a) the owner did not include it, or (b) the teacher has no access on GitHub. The page says "Ask your organisation's GitHub owner to add <repo>", with the install-request link.
3. **Forgejo user:** "Log in with Codeberg/your Forgejo" (OpenID Connect). Then "Connect a bank". Either OAuth, with a warning that this gives the app access to all their repositories there, or "paste a key limited to one repository" with step-by-step help.
4. **Picking a question only previews it.** Viewing banks and questions makes only read calls. Branches, PRs and issues are created only when the user asks (Michele's rule; CLAUDE.md). The token's write permission doesn't change that rule. The rule stays in code, as today.

---

## 8. Recommendations (one list)

1. **GitHub App** (Any account; webhooks off in v1). Permissions:

   | Permission | Access |
   |---|---|
   | Contents | Read & write |
   | Pull requests | Read & write |
   | Issues | Read & write |
   | Metadata | Read |

   No Workflows. No Email unless needed. User-token expiry left **on**. PKCE plus `state` on every authorization.
2. **User tokens for every user action. Installation tokens only for no-user housekeeping**, if ever (e.g. a nightly sweep of abandoned branches, attributed to the app).
3. **Serialised token refresh** (database row lock or one broker), refreshing ahead of expiry, and "Please reconnect GitHub" on a dead refresh token.
4. **Retire `gh` from the server path:** a thin REST `GitHubHost` and `ForgejoHost` behind `RepoHost`. Git keeps running as a subprocess, with tokens passed only through `GIT_CONFIG_COUNT`/`extraHeader` or askpass, the helper reset, prompts off, a timeout, and redacted errors.
5. **Commit identity from the logged-in user** (GitHub ID-based no-reply address).
6. **Forgejo:** OpenID Connect login; repo access by OAuth (with a broad-access warning) or a pasted repo-scoped token. Capability flags for sub-issues. **Do not offer Codeberg as a bank host** for paying users.
7. **Server-side sessions** (`__Host-`, HttpOnly, Secure, SameSite=Strict, one origin, a CSRF header plus a signed token, Sec-Fetch-Site/Origin checks, an ownership check on every run and SSE route). All third-party tokens encrypted at rest with the same mechanism as D8's model keys.
8. **Identity and repo connection as separate tables**, linked only by an explicit logged-in action.
9. **Gate the push-to-`main` admin tools** behind an interface confirmation, or leave them out of hosted v1.

---

## 9. Problems found with already-decided items (flags, not reopenings)

- **D7, GitHub as the only login at launch.** Teachers worldwide may not have, or want, a GitHub account. Signing up for GitHub to use a question-writing tool is friction and breaks the plain-words rule. Keeping identity separate (decided) makes adding email or Google login later cheap, **but a teacher without a repo host would still have nowhere to keep a bank.** See open question 1.
- **D7, "Forgejo login kept possible".** It is possible, but repo access through Forgejo OAuth is **full-account** (no scopes) [F1]. That is a real gap in least privilege compared with GitHub, and it bears on the repo-agnostic goal: the two hosts will not offer equal safety. The repo-scoped PAT closes the gap at an experience cost.
- **Codeberg's terms** (private repos FLOSS-only; restriction on mostly-AI-generated projects) [F5] make the obvious "public Forgejo" unsuitable for banks.
- **Sub-issues are GitHub-only.** Issue hierarchy, as used today (`create_issue(parent=…)`, `view_issue` returning `parent,subIssues`), cannot be repo-agnostic as is.
- **Error text includes argv** (`question_bank.py:640`). Any design that puts a token on the git command line or in the remote URL would leak it to the UI and logs.
- **D8 and D11 interplay:** refresh tokens rotate on use [G3] and the grounding file recommends several worker processes. Without a serialised refresh, users will be logged out at random.

---

## 10. Open questions for Michele

1. **Teachers without a GitHub account:** do we (a) require one, (b) add email or Google login and run **our own Forgejo** as the default home for their banks (we become responsible for storing their data and backups), or (c) store such banks in our own database and offer "connect GitHub/Forgejo" later?
2. **Session length:** how often may a teacher be asked to log in again? (Proposal: idle 7 days, absolute 30 days, with re-confirmation before adding keys or connecting repos.)
3. **Forgejo repo access:** is full-account OAuth acceptable with a warning, or only repo-scoped pasted tokens?
4. **Sub-issues on Forgejo:** degrade gracefully ("Part of #N" in the body), or GitHub-only?
5. **Admin tools that push to `main`:** keep them in the hosted product behind a confirmation button, or drop them?
6. **Commit authorship:** is "teacher as author, `Co-authored-by` the app" the record you want, or "the app as author, committed for the teacher"?
7. **GitHub Enterprise Server** (some universities run their own): in scope? A GitHub App is registered per GHES instance (UNVERIFIED detail), so this would be the same per-instance registration problem as Forgejo.

---

## 11. UNVERIFIED (could not confirm from an official source today)

- That a GitHub App **user** access token (`ghu_`) works as the HTTPS git password (`x-access-token:` or any username). It is documented only for installation tokens [G6], and the general page says "personal access token" [G21]. **Test before building.**
- The exact GitHub permission name shown for `POST /user/repos` / template generation (the extraction said "Repository creation"; historically "Administration").
- The auth method for `DELETE /applications/{client_id}/grant` (I believe Basic auth with client id and secret; the extracted text did not say).
- Forgejo `[oauth2]` defaults: refresh-token lifetime, `INVALIDATE_REFRESH_TOKENS`, and whether refresh tokens rotate.
- Whether Forgejo's "administrative rights" sentence applies to all OAuth apps or only admin-registered ones. I treated all as full access.
- The username to pair with a Forgejo OAuth token for git over HTTPS. That PATs work as a git password is stated by Fedora's Forgejo docs [F7], not by forgejo.org.
- When Forgejo added repo-scoped ("Specific repositories") tokens.
- Field names: Forgejo PR close via PATCH `state`; the `type=issues` filter on Forgejo issue list; how GitHub's issue list includes PRs.
- Whether Codeberg would consider STACK XML written by agents "code written by generative AI".
- GitLab REST needing `api` scope for MRs and issues (inferred from the scope descriptions).
- Org policies on fine-grained PAT approval (not researched; the PAT route is not recommended).
- GitHub Enterprise Server per-instance app registration.
- Forgejo's per-instance no-reply email format.
- `Co-authored-by` rendering for a bot identity.

---

## 12. Sources (all accessed 2026-10-03; no page showed a last-updated date unless noted)

GitHub (docs.github.com unless noted)
- [G1] Differences between GitHub Apps and OAuth apps: https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/differences-between-github-apps-and-oauth-apps
- [G2] Generating a user access token for a GitHub App: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app
- [G3] Refreshing user access tokens: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens
- [G4] Deciding when to build a GitHub App: https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/deciding-when-to-build-a-github-app
- [G5] Generating an installation access token: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app
- [G6] Authenticating as a GitHub App installation: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation
- [G7] Authenticating with a GitHub App on behalf of a user: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user
- [G8] Installing a GitHub App from a third party: https://docs.github.com/en/apps/using-github-apps/installing-a-github-app-from-a-third-party
- [G9] Reviewing and modifying installed GitHub Apps: https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps
- [G10] Best practices for creating a GitHub App: https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app
- [G11] Permissions required for GitHub Apps: https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps
- [G12] Using webhooks with GitHub Apps: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/using-webhooks-with-github-apps
- [G13] Webhook events and payloads: https://docs.github.com/en/webhooks/webhook-events-and-payloads
- [G14] About OAuth app access restrictions: https://docs.github.com/en/organizations/managing-oauth-access-to-your-organizations-data/about-oauth-app-access-restrictions
- [G15] Rate limits for the REST API: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
- [G16] About authentication with a GitHub App: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app
- [G17] Generating a JWT for a GitHub App: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app
- [G18] REST API: GitHub Apps: https://docs.github.com/en/rest/apps/apps
- [G19] About the user authorization callback URL: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-user-authorization-callback-url
- [G20] GitHub changelog, "PKCE support for OAuth and GitHub App authentication", 2025-07-14: https://github.blog/changelog/2025-07-14-pkce-support-for-oauth-and-github-app-authentication/
- [G21] About authentication to GitHub (token prefixes): https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github
- [G22] Registering a GitHub App: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app
- [G23] Choosing permissions for a GitHub App: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app
- [G24] Sharing your GitHub App: https://docs.github.com/en/apps/sharing-github-apps/sharing-your-github-app
- [G25] Authorizing GitHub Apps: https://docs.github.com/en/apps/using-github-apps/authorizing-github-apps
- [G26] About the setup URL: https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-setup-url
- [G27] Email addresses reference: https://docs.github.com/en/account-and-profile/reference/email-addresses-reference
- [G28] REST API: OAuth authorizations: https://docs.github.com/en/rest/apps/oauth-applications

Forgejo / Codeberg
- [F1] Forgejo docs, OAuth2 provider (v16.0): https://forgejo.org/docs/latest/user/oauth2-provider/
- [F2] Forgejo docs, Access token scope (v16.0, latest v16.0.5): https://forgejo.org/docs/latest/user/token-scope/
- [F3] Forgejo docs, API usage (v16.0): https://forgejo.org/docs/latest/user/api-usage/
- [F4] Codeberg live OpenAPI document (Forgejo `16.0.0-dev-753-6bcc6da0+gitea-1.22.0`), measured: https://codeberg.org/swagger.v1.json. Also measured: https://codeberg.org/.well-known/openid-configuration and https://codeberg.org/api/v1/version
- [F5] Codeberg Terms of Use (repo commit 2026-07-21): https://codeberg.org/codeberg/org/src/branch/main/TermsOfUse.md
- [F6] Forgejo docs, Configuration cheat sheet: https://forgejo.org/docs/latest/admin/config-cheat-sheet/ (the `[oauth2]` defaults were not extractable)
- [F7] Fedora Forge (a Forgejo instance) docs, HTTPS authentication: https://docs.fedoraproject.org/fi/forge-documentation/using_http_auth/ (secondary source; not forgejo.org)

GitLab
- [L1] GitLab OAuth 2.0 identity provider API: https://docs.gitlab.com/api/oauth2/
- [L2] GitLab as an OAuth 2.0 provider (scopes): https://docs.gitlab.com/integration/oauth_provider/

Standards, security guidance, tools
- [S1] OWASP Session Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- [S2] OWASP CSRF Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
- [S3] RFC 10017 / BCP 212, "OAuth 2.0 for Browser-Based Applications", August 2026: https://www.rfc-editor.org/rfc/rfc10017.html (datatracker: https://datatracker.ietf.org/doc/draft-ietf-oauth-browser-based-apps/). This is newer than my training data; confirmed only by these two fetches.
- [S4] RFC 9700, OAuth 2.0 Security Best Current Practice, January 2025: https://www.rfc-editor.org/rfc/rfc9700.html
- [S5] Starlette middleware (SessionMiddleware): https://starlette.dev/middleware/
- [S6] git(1) environment variables (docs v2.56.0): https://git-scm.com/docs/git
- [S7] git-config(1): `GIT_CONFIG_COUNT`, `http.extraHeader`. Quoted from the git 2.53.0 docs installed on this machine (`C:/Program Files/Git/mingw64/share/doc/git-doc/git-config.html`); the online page was truncated in the fetch: https://git-scm.com/docs/git-config
- [S8] gitcredentials(7), empty `credential.helper` resets the list. Local git 2.53.0 docs (`gitcredentials.html`); online: https://git-scm.com/docs/gitcredentials
- [S9] GitHub CLI manual, environment: https://cli.github.com/manual/gh_help_environment
