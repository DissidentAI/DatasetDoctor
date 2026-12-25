# Deploy on Hugging Face Spaces

Nothing here runs by itself. You publish when you are ready.

1. Create an empty Space with the **Docker** SDK. The free CPU hardware is enough.
2. Prepare the folder:

   ```bash
   python scripts/prepare_space.py
   ```

3. Look at `dist-space/`, then upload it:

   ```bash
   hf upload DissidentAI/DatasetDoctor dist-space . --repo-type space
   ```

The Space needs no secret. Do not add a Hugging Face token: the app would ignore it.

## Settings

| Variable | Default | Role |
| --- | --- | --- |
| `DD_WARM` | `1` in Docker | Checks the three example datasets at startup, then every hour |
| `DD_TRUST_PROXY` | `1` in Docker | Reads the visitor address from the proxy, for rate limiting only |
| `DD_PUBLIC_URL` | detected on Spaces | Public address used in link previews |

Each visitor can start 12 fresh audits per minute, and the whole app 60. Cached reports are not limited.

Share the direct address (`https://dissidentai-datasetdoctor.hf.space/?dataset=owner/name`) on social networks: link previews do not work from the framed Space page.
