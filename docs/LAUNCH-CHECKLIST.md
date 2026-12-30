# Launch checklist

What has to be set on GitHub once this branch is on `main`, before the forms and the daily scan answer anyone.

## Settings

1. **Actions → General → Workflow permissions:** "Read and write permissions", and tick **"Allow GitHub Actions to create
   and approve pull requests"**. Without the tick the workflows cannot open the `server-checks` or `contributors` pull request.
2. **Pages:** source `gh-pages`, folder `/`. The pages and badges the workflows write go there.
3. **Branch protection on `main`** stays as it is. No workflow writes to `main`: entries arrive in the `server-checks` pull
   request, credit in the `contributors` pull request. A pull request opened by a workflow does not start CI by itself; close
   and reopen it, or push to it, to run the checks before merging.

## Labels

| Label | Set by | Meaning |
|---|---|---|
| `new-server` | the add-a-server form | starts the check |
| `checked` | add-a-server workflow | the page and badge are live |
| `needs-command` | add-a-server workflow | the command was refused or the server did not answer |
| `claim` | the claim form | starts the claim check |
| `claimed` | claim workflow | the page now names its maintainer |
| `good first issue`, `help wanted` | a maintainer | open tasks ([OPEN-TASKS.md](OPEN-TASKS.md)) |

```sh
gh label create checked -c 14684a; gh label create needs-command -c c2452a; gh label create claim -c 3658d7; gh label create claimed -c 14684a
```

## First runs

1. Open one add-a-server issue with `npx -y @modelcontextprotocol/server-memory`: a comment with the page, the badge and a
   share link comes back, and the `server-checks` pull request opens.
2. Run **Actions → seed scan → Run workflow** with a cap of 10. Ten unclaimed pages appear; their entries join the pull request.
3. Claim one page you own: put its badge in that repository's README and send the claim form.
4. Merge the `server-checks` pull request, then rebuild the site so the board's table lists them.

## Limits to know

- Anyone can send any package to the add-a-server form; its page says "sent by", not "maintained by". Only a claim names a
  maintainer.
- The seed scan checks at most the cap a run (default 50) and skips servers checked in the last 30 days.
- A server that needs a key to start, or does not answer `tools/list` within two minutes, gets no page from the scan.
- What a tool list declares is read, not proven. The badge says "checked", never "passed".
