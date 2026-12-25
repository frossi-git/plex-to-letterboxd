# Plex Cloud to Letterboxd

Export movies from a Plex account's cloud Watch History without connecting to Plex Media Server.

## Token security

The script requests a Plex token interactively through a hidden prompt and does not save it to disk.

## Requirements

- Python 3.9 or newer
- A valid Plex token
- Your Plex profile UUID

No external Python libraries are required.

## Running

1. Open a terminal in the project directory.
2. Run:

   ```bash
   python3 plex_to_letterboxd.py
   ```

3. Enter your Plex token when prompted. The input is hidden.
4. Enter your Plex profile UUID when prompted.

The token is never written to a file, log, or console output. Optional environment variables are documented below.

## Configuration

```bash
export PLEX_TOKEN="replace-with-your-token"
export PLEX_USER_UUID="replace-with-your-profile-uuid"
export PLEX_CLIENT_IDENTIFIER="plex-letterboxd-exporter"
```

Using environment variables is optional. If `PLEX_TOKEN` is not set, the script requests the token interactively. If `PLEX_USER_UUID` is not set, the script requests the UUID interactively.

## Output

The `export/` directory contains:

- `letterboxd_import.csv`: UTF-8 CSV with BOM and `Title`, `Year`, and `WatchedDate` columns.
- `plex_movies.json`: exported movie data, including Plex IDs and watch dates.
- `unmatched_movies.csv`: review copy of the exported titles.

The query uses `GetWatchHistoryHub` at `https://community.plex.tv/api` with cursor-based pagination (`first=50`, `pageInfo.endCursor`). It keeps only items whose `metadataItem.type` is `movie` and deduplicates them by Plex metadata ID.

Exported files are ignored by Git and may contain personal Watch History data. Do not commit or share the `export/` directory.

## Letterboxd import

Open [Letterboxd Import](https://letterboxd.com/import/) and upload `export/letterboxd_import.csv`.

The file contains `Title`, `Year`, and `WatchedDate`, so Letterboxd makes best-effort matches and imports available watch dates. Dates use `YYYY-MM-DD`. Review the preview and correct any wrong matches before confirming. Letterboxd cannot be used to reverse an import after confirmation.

## Limitations

- `community.plex.tv/api` is a GraphQL API used by Plex Web, but it is not a stable public API with a guaranteed contract.
- Cloud Watch History includes only activity synchronized to Plex Cloud.
- Movies watched more than once are exported once, using the latest watch date; Letterboxd diary imports may have additional behavior for repeated watches.
- When Plex does not expose a watch date for a movie, the `WatchedDate` field is left blank.
- Title/year matching is approximate. Exact matches require identifiers such as `tmdbID`, `imdbID`, or `LetterboxdURI`; this tool does not invent those identifiers.

## Privacy

- The script does not persist the Plex token.
- The script does not include a default profile UUID or personal client identifier.
- Generated export files are ignored by Git and should be treated as personal data.

## License

GPL-3.0. See [LICENSE](LICENSE).
