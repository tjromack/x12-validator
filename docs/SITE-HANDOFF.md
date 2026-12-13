# Site handoff: putting x12-validator on tjromack.com

For a Claude Code session in `tjromack-site`. Follow that repo's `CLAUDE.md` and
`docs/06-PROJECT-UPDATES.md`, which win over anything here. This file is a map of the surfaces,
not a source of numbers: re-derive every number from this repo before it goes on the site.

## Preconditions

1. **The repo is public.** `/builds` lists public repos from the GitHub API, so the tile appears
   at the next site build once the repo is public. Until then the case study's `repo:` link would
   404, which the site forbids.
2. **The numbers are current.** Run `python tools/verify_report.py` in this repo. Exit 0 means
   VERIFICATION.md, the README and `docs/card.md` match the code.
3. **§01 gate cleared.** `docs/SELF-SCORE.md` scores 15/16. The site's rule is that nothing goes on
   it before 14.

## Surfaces

| Surface | Site file | Source in this repo |
|---|---|---|
| Case study | `src/content/projects/x12-validator.mdx` | `docs/CASE-STUDY.md`: frontmatter and body, MDX-ready |
| `/builds` tile | `buildOverrides` in `src/data/builds.ts` | `docs/card.md`, *Site entry* block (generated) |
| GitHub description and topics | (derived by the site) | Set on the repo: the tile's blurb and stack chips derive from them |

## Steps

1. Copy `docs/CASE-STUDY.md` to `src/content/projects/x12-validator.mdx`. Re-check each number
   against `VERIFICATION.md`. Remove the leading `{/* … */}` comment. Set `draft: false` when it is
   ready to publish.
2. Paste the *Site entry* block from `docs/card.md` into `buildOverrides`.
3. `npx astro check` and `npm run build` must pass clean. A warning is a bug there.
4. Replace the card's `[TKTK]` write-up link. The case study's URL is `/work/x12-validator`, if
   that is how the site routes project slugs; check the routes. Make the edit in
   `tools/verify_report.py` (`render_card`), then run `--write`.
