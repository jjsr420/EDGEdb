# EDGEdatabase

EDGEdb inside EDGEkit: a sidebar view over the shipped-file catalogue of Cyberpunk 2077.

- Search everything at once — file names, TweakDB records and labels, script symbols, materials, explanations, scenes, world sectors, quest resources.
- Click a hit for the key's dossier: stored copies in both builds, import links both directions, the explanation row with evidence.
- "Open in explorer" jumps to the same key in the EDGEdb web explorer.

Read-only. The extension talks to the EDGEdb API (default `http://127.0.0.1:8787`, configurable under Settings → EDGEdatabase → Api Url). The database itself never leaves the machine that runs it — the extension only receives JSON answers.

## Setup

The EDGEdb API must be reachable at the configured address. Point the setting at a hosted database to query it from anywhere.
