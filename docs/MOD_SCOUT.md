# ModScout — reuse-first discovery

Before requesting a game's large assets or rebuilding a mod, research an existing solution. Determine the exact game/store/edition, target build (verify the latest stable version from official patch notes or store), enabled loader and desired features. A mod version is NOT a game version. ModScout does not claim to know the current game version automatically.

## Search

Offline first:

    reverseforge mod-scout "Game Name" "desired functionality" --edition "PC Steam" --version "known build" > runs/mod-discovery.json

The report has query links (with and without requested game version) for Nexus Mods, GameBanana, GitHub, Modrinth, CurseForge, Steam Workshop, ModDB, mod.io and Thunderstore. Use the browser or the AI's authorized web search to examine official pages and author notes, including older mods with compatible loaders. Do not assume an empty search proves no mod exists.

Optional small network calls, user-initiated, public metadata only:

    reverseforge mod-scout "Game Name" "feature" --provider github --provider gamebanana --gamebanana-id 123 --allow-network --limit 10
    reverseforge mod-scout Minecraft "accessibility" --version 1.21.1 --provider modrinth --allow-network
    reverseforge mod-scout "Game Name" "feature" --provider nexus --nexus-domain game-slug --allow-network
    reverseforge mod-scout "Lethal Company" "shotgun" --provider thunderstore --thunderstore-community lethal-company --pages 2 --allow-network

Replace example IDs with verified actual game IDs. GitHub is keyword metadata only; GameBanana is one game-scoped page using the web API, which may change or block access; Modrinth is currently Minecraft-only, filtered by the supplied version. Nexus uses the public search of the site over all mods of the game and needs no key since 3.9.0. It is in development and may change. Respect the Nexus [API AUP](https://help.nexusmods.com/article/114-api-acceptable-use-policy) and rate limits. No scraping or retries on access denial. CurseForge, Steam Workshop, ModDB and mod.io are manual web queries, not yet API integrations.

`--pages` asks for up to three pages per source and stops when nothing follows; `more` in the status says that the source has more. If a source answers with a rate limit, the status is `rate_limited` with the pause it named; nothing is tried again. Thunderstore uses the listing of the site itself, which is not in its published API and may change.

### Search with filters (3.9.0)
The page **Mods & jogos** and these commands use `reverseforge/modsearch.py`:

    reverseforge mod-games "Skyrim Special Edition" --allow-network
    reverseforge mod-options nexus=skyrimspecialedition --allow-network
    reverseforge mod-search hud --in nexus=skyrimspecialedition --category "nexus=User Interface" --sort downloads --days 365 --allow-network
    reverseforge mod-search hud --in nexus=lethalcompany --in thunderstore=lethal-company --allow-network

- Each source answers with `filters`: `server` (the site looked through all its mods), `local` (only the mods of this page were checked here) or `none` (the site does not tell this, so nothing was filtered). `coverage` is `page` while a local filter has not seen everything.
- `total` is the number at the site, before local filters. Facts that a site does not give are `null`.
- **Nexus by relevance:** equal questions come back in two different orders, so pages asked one by one repeated mods and lost others (288 of 322 were reachable). The first 80 are now one answer, and the others follow by downloads. `relevant` says so.
- Equal titles in two sites are marked as a hint, not as the same mod.
- Kept searches, the last 30 searches and the mods marked as "Já tenho" are in `mod-searches.json` in the ReverseForge folder. No results are kept there. Nothing looks into a game folder.
- ModDB has no public interface and opens in the browser.

### Sources with a key (4.6.0)
CurseForge, mod.io and Steam Workshop join the same search when the person saved a key (page **Integrações e APIs**, or `credential-set curseforge|modio|steam`). Without a key nothing is sent to them, and they open in the browser.
- **CurseForge:** words, categories and version of the game are filtered by the site; author, loader, date and numbers only in this page.
- **mod.io:** words and dates by the site, the rest only in this page.
- **Steam Workshop:** it has no search of games by name. The number comes from the games of Steam on this computer, or the person writes it. Steam counts who subscribes, and this number is not shown as downloads.
- **Not proven:** these parts follow the documentation of each service and were tested with stand-ins. The real services were asked with false keys, which they refused as expected. Nobody has used a real key here yet.
- **GitHub:** with a saved token more searches are allowed. It is used only for what everybody can see: a search asks for public repositories, and one repository gets the token only after GitHub said that it is public. An agent can therefore not reach a private repository in this way.

### Files of a found mod, and the library (4.6.0)
**Baixar** in Explorar mods, or **Arquivos** in a work, lists the files of one mod: name, version, date, size, loaders, versions of the game, dependencies and what the site's own scan says. After a yes, one file goes to `inputs/` of the open project. `reverseforge/modlibrary.py`.

| Site | Files | Checked after the download |
| --- | --- | --- |
| Modrinth | direct | size, SHA-512 |
| Thunderstore | direct, newest version | size told by the server; the site has no checksum |
| GitHub releases | direct | size, SHA-256 where GitHub has it |
| GameBanana | direct | size, MD5 |
| CurseForge | with a key, unless the author forbids it | size, SHA-1 or MD5 |
| mod.io | with a key | size, MD5 |
| Nexus Mods | list without a key; the file only for premium members, a rule of Nexus | size told by the site |
| Steam Workshop | only through Steam | – |

- Where a file cannot come this way, its page opens and **Já baixei: adicionar** takes the file from the browser. It is compared with what the site tells.
- An address may only lead to the servers of the same site, over HTTPS; each step is checked by hand. A key goes to the API of its site and never to a server with files.
- A file that is cut off, larger or with another checksum is not kept. Nothing is opened, unpacked, run or installed. MD5 and SHA-1 find broken files, not a planned forgery.
- **Biblioteca de mods** keeps for each project origin, versions, notes and history in `private/mods/library.json`. **Verificar atualizações** asks the sites for newer files and loads nothing. **Criar cópia** writes one ZIP with the list and the files; **Ler uma cópia** adds it to another project after every checksum was tested. Removing a mod from the list keeps its files.
- **Real check (2026-12-29):** one file each from Modrinth, Thunderstore and GameBanana, loaded by the engine and recorded. **Only with stand-ins:** GitHub, CurseForge, mod.io and Nexus.

### One mod in full, and side by side (after 5.1.0)
The title or the picture of a found mod opens it in the Studio. `reverseforge/moddetails.py` asks the site once and keeps the answer for ten minutes.

- **Shown:** summary, pictures, what it needs by name with its page, versions of the game and loaders, files, licence, permissions, links and the description. HTML, Markdown and BBCode become plain blocks of text; no code or picture address of the page reaches the window, and pictures come only from the servers of the sites.
- **Never filled in:** what a site does not tell stands as "não informado". Nexus does not tell permissions to programs, and Steam does not list files.
- **Nexus without a key:** details and the list of files come from its public GraphQL. Loading a file still follows the rule of the table above.
- **Comparar** puts up to four mods side by side. Downloads and votes of different sites are not the same measure, and the window says so.
- **Traduzir com um agente** and **Perguntar se serve para mim** write a message in the chat. Nothing is sent before the person presses Enviar, and the answer uses the quota of the person's account.
- **Real check (2026-12-30), without a key:** Nexus, Modrinth, GameBanana and Thunderstore. **Only with stand-ins:** GitHub, CurseForge, mod.io and Steam.

### More than mods (4.5.0)
`reverseforge/research.py` is one search for the window, the workshop and every agent of a project:

    reverseforge research PROJECT projects "il2cpp dumper" --allow-network
    reverseforge research PROJECT packages harmony --place nuget --allow-network
    reverseforge research-read PROJECT nuget:Lib.Harmony --allow-network
    reverseforge research-list PROJECT

| Kind | Asks |
|---|---|
| `mods` | the sites of the search above, by the name of the game |
| `projects`, `issues` | GitHub |
| `packages` | NuGet, npm, Maven Central, crates.io, PyPI (by exact name) |
| `docs` | Microsoft Learn |
| `answers` | Stack Overflow and Reverse Engineering on Stack Exchange |

- Each result has its license and **terms**: `open`, `weak` or `strong` (share alike), `limited`, `unknown`. Public is not the same as free to reuse. The terms come from the name of the license and are no legal advice.
- Answers are kept in the project for 1 to 14 days, so the same question goes out once. If a site failed, the answer counts for 10 minutes. `--again` asks anew.
- A site that asks for a pause gets it, and the answer says so. No result does not prove that nothing exists.

### Which releases exist, and for which game version

    reverseforge mod-versions https://modrinth.com/mod/sodium --game-version 1.21.1 --loader neoforge --allow-network
    reverseforge mod-versions https://thunderstore.io/c/lethal-company/p/BepInEx/BepInExPack/ --allow-network
    reverseforge mod-versions https://github.com/OWNER/REPOSITORY --allow-network

`game_version_evidence` is `declared` when a release names exactly this version, `not_declared` when releases name others, and `not_stated` when the site has no such field, as on Thunderstore and GitHub. The compatibility stays `unverified` in every case. Nothing is downloaded.

## Compare and obtain

For the default personal, non-commercial workflow, follow [Personal use and proportionate review](PERSONAL_USE.md). A short record of candidate URL, version, requirements, chosen approach and any known restrictions is enough for research or an independent original implementation. Unknown license metadata does not block researching features or writing original code. It does not authorize copying or distributing third-party files. Use the formal review record below when adapting or acquiring third-party source; keep repository and release checks when distributing.

Record candidates with evidence URLs and actual supported game builds. Prefer, in order: an existing suitable mod as separately installed dependency; an extension with a documented API; adaptation of licensed/authorized source with notices; original implementation when needed. Never infer rights from public availability or a repository's license metadata alone. Do not merge/copy protected game assets, source without permission, or distribute third-party files without verified permission. If a license is unknown/denied, do not copy; obtain permission or implement an original solution. No mod archive or binary is automatically downloaded. Selected authorized text files from a public GitHub repository may be fetched using the explicit source command below. Follow the official mod page/download process with the user's authorized account and any required manual confirmation; a file may need the user to provide it. Do not share tokens, bypass access gates, or upload mods into the public engine repo.

Create a JSON review record local to the project:

    {
      "game": "Original Game",
      "edition": "PC",
      "target_game_version": "2.0",
      "target_version_source": "https://example.test/official-patch",
      "feature": "HUD",
      "mod_title": "Original helper",
      "mod_version": "3.1",
      "mod_url": "https://github.com/original/helper",
      "compatibility_source": "https://github.com/original/helper/releases",
      "license_source": "https://github.com/original/helper/blob/main/LICENSE",
      "license_id": "MIT",
      "permission_note": "Example placeholder; verify actual file and license before approving",
      "permission_status": "unknown",
      "requested_action": "adapt",
      "declared_game_versions": ["2.0"]
    }

    reverseforge mod-review runs/candidate.json --authorized

The review reports exact declared version matches but never runtime compatibility. Review status must be supported by actual evidence; 'confirmed_by_reviewer' is a human assertion, not legal validation. Reuse decisions are candidates for approval, not authorization grants.

For a user-authorized locally downloaded ZIP:

    reverseforge mod-intake inputs/mod.zip --source https://github.com/original/helper --authorized > runs/mod-intake.json

This records SHA-256 and bounded ZIP directory metadata, source/config files, possible executables/scripts and license candidates. No extraction, binary execution or malware verification, no actual source reading in this step. ZIP64, encrypted archives, symlinks and unsafe paths rejected; other formats and larger archives require an authorized isolated workflow. After intake, inspect only authorized source files in a safe environment; compare structures and interfaces, reuse only what the actual permission allows. Keep private input and discovered mod assets out of public Git. Attach discovery, review, and intake receipts to the individual project ledger. Actual runtime compatibility requires authorized game/loader tests.

## Explicit pinned source acquisition

After human-reviewed adaptation permission, use the canonical public GitHub repository URL in the review record, record the exact commit and explicit text file paths:

    reverseforge mod-source-fetch runs/candidate.json --commit EXACT_40_HEX_SHA --file src/Example.cs --file LICENSE --out runs/reviewed-source --authorized --allow-network

The command requests at most eight selected UTF-8 source/config/license files, maximum 256 KiB each, at the requested commit through GitHub's public Contents API. It verifies each returned Git blob hash, stores SHA-256 and the review ID in the receipt, and writes only into a fresh local inputs/ or runs/ directory. It refuses binaries, arbitrary download URLs, unknown permission and unsafe paths. No file is executed. This is an explicit acquisition workflow, not automatic legal approval or automatic code integration. Include the license/notice and verify them at the exact revision before reusing source. The mock test exercises retrieval, permission and pinned content verification; no third-party mod source is used in automated tests.

## Multi-AI handoff

The assigned agent researches candidates and official versions, records a short outcome (including no suitable candidate or inability to search), and proceeds with an authorized original implementation without a separate license-approval round. ChatGPT and Claude share implementation/review work; a third agent is optional. For actual third-party source adaptation or distribution, review the applicable permission, relevant files, compatibility and attribution, and obtain required approval before proceeding. Open-source/license metadata is a hint, not authorization. A public mod release should list dependencies, attribution and credits.

Verified GitHub Actions run: https://github.com/reverseai001/reverseforge-ai/actions/runs/52146680463 — all 119 tests passed, and real GitHub, Modrinth and GameBanana metadata requests returned 3 results each (test limit). Nexus and pinned source acquisition are mock-tested; the other four sources remain manual search plans. No actual third-party source or mod archive was downloaded.

### Nexus v1.5 (history; replaced in 3.9.0)
A live authenticated Codespaces check returned ten recent update records, but their first entries had no name. The adapter now resolves ID-only records through the individual mod metadata endpoint, with at most five detail requests per invocation, no automatic retries, and partial status if a detail request fails. Search remains limited to a recent sample, not the complete catalog. Store NEXUS_API_KEY only in a private environment secret; do not include the value in command arguments or logs.

### Nexus v1.7 live diagnosis (history; replaced in 3.9.0)
Authenticated Codespaces retest on Skyrim Special Edition: original hydration returned partial because recent records included explicitly unavailable/not_published items. Direct detail for an unavailable entry had the correct ID/domain but no name; known public mod 12604 returned published, available and name present. The adapter now skips explicitly unavailable/non-published recent entries before hydration, and skips details that become unavailable. New offline regression tests cover both cases. Corrected end-to-end discovery not yet rerun live. Codespace stopped after diagnosis to preserve usage.

## Which sources a search asks (4.6.0)
A game from a shop has a longer name than the catalog of a site. Each source gets the full title first, then shorter forms: without the edition, and the part after a colon. A row counts only if its name is one of these forms, and `how` tells which: `same`, `edition`, `part`, `only`, `words` (GitHub has no catalog of games). Two games that fit are a question for the person, never a guess.

| State | Meaning |
| --- | --- |
| `consulted` | Every search was answered |
| `partial` | Some searches failed |
| `failed` | No answer, with the reason |
| `not_chosen` | The person chose other sources |
| `needs_key` | Works only with a key of the person |
| `no_game`, `unclear_game` | The site does not know the game, or knows several |

## Mods that are already in a game (4.6.0)
`reverseforge/modinventory.py` reads what mod managers wrote down and changes nothing. It runs after a click, and the answer stays in the project.
- **Mod Organizer 2:** `ModOrganizer.ini`, the profile, `modlist.txt` with order and state, `meta.ini` of each mod, files that two active mods share, and the load order. It is looked for in the folder of the named instances, beside the program that opens the links of Nexus Mods, where Windows says it is installed, and in a short list of usual folders (`FOLDERS`). No disk is searched. The answer says where was looked and, for each one found, why it is not used: another game, another folder of the same game, or an older one of two. A person can choose the folder of the program, of the instance, or the one above; the choice is kept until it is forgotten.
- **Vortex:** the list of deployed files that it leaves in the folder of the game. A mod that is installed there but not deployed is not in that list. Without a list in this game, the window says whether Vortex is on the computer and names the games it keeps mods for, from the names of its folders.
- **Load order of Bethesda games:** missing masters, with the difference between not there, not active and inside a disabled mod.
- **r2modman and the Thunderstore Mod Manager:** `profiles/NAME/mods.yml` in their data folder. The profile that was changed last is used, or the one that the person chooses; which one the program shows now is only in its own database. A missing or disabled dependency of an active mod is told.
- **Not read:** the Nexus Mods App (ended by Nexus Mods in January 2026), CurseForge, and saves.

"There is a newer version" is what the manager noted at its last check. A mod with the same name but no id is only "maybe installed".
