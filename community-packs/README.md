# Pluggable Experience Packs (可插拔经验包分区)

> **Why Experience Packs ≠ Skills?**  
> A **Skill** teaches an AI how to perform *one* specific workflow.  
> An **Experience Pack** is a **composite brain cartridge** (by **author** or by **domain**) holding dozens of cross-domain battle-tested pitfalls & rules. Plug in an author's entire composite experience in 1 command, or unplug it cleanly anytime with **zero residue** and **zero impact on your own personal experiences**!

## Built-in Packs

| Pack ID | Kind | Author | Lessons | One-Command Plug-In |
|---|---|---|---|---|
| **`diaomaonoble`** *(All-in-One Author Pack)* | `author` (composite) | `@diaomaonoble` | **52** | `python ep.py pack install diaomaonoble` |
| `windows-python` | `domain` | `@diaomaonoble` | 15 | `python ep.py pack install windows-python` |
| `cdp-scraping` | `domain` | `@diaomaonoble` | 14 | `python ep.py pack install cdp-scraping` |
| `ragflow-mcp` | `domain` | `@diaomaonoble` | 12 | `python ep.py pack install ragflow-mcp` |
| `hardware-ops` | `domain` | `@diaomaonoble` | 11 | `python ep.py pack install hardware-ops` |

## Hot-Swap Commands

```bash
# List available & currently installed packs
python ep.py --root ~/.ai-epistemology pack list

# Plug in an author's entire composite experience pack (or a local third-party pack folder)
python ep.py --root ~/.ai-epistemology pack install diaomaonoble
python ep.py --root ~/.ai-epistemology pack install /path/to/friend-experience-pack

# Unplug cleanly — removes ONLY `memory/pack--diaomaonoble/`, never touches your own lessons!
python ep.py --root ~/.ai-epistemology pack remove diaomaonoble

# Export your own sanitized experiences as a shareable pack for friends
python ep.py --root ~/.ai-epistemology pack export --id my-pack --author myname --out ./my-pack
```
