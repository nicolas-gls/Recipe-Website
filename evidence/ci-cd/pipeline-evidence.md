# CI/CD pipeline evidence

Captured: 2026-11-29

The links below are public GitHub Actions and repository links. No credentials,
tokens, subscription IDs, tenant IDs, or storage keys are included.

## Final successful deployment

- Successful CD run: [run 46286573096](https://github.com/nicolas-gls/Recipe-Website/actions/runs/46286573096)
- Deployed commit: [4b504202cc3490fb90cb398f64d498c9b0490984](https://github.com/nicolas-gls/Recipe-Website/commit/4b504202cc3490fb90cb398f64d498c9b0490984)
- Result: CI gate passed, both images were built and pushed, Azure revisions were deployed, the UI was uploaded, and post-deployment verification passed.

This is the final deployed revision used by the Shopping migration 003 and
live persistence evidence.

The earlier successful deployment used for the original migration 002
evidence remains available as run [45594299958](https://github.com/nicolas-gls/Recipe-Website/actions/runs/45594299958) for historical comparison.

## Failed deployment and fix

- Failed CD run: [run 45493067319](https://github.com/nicolas-gls/Recipe-Website/actions/runs/45493067319)
- Failed commit: [2cebc3ed44e002eb8a67ec2ce032b3ffb7a25182](https://github.com/nicolas-gls/Recipe-Website/commit/2cebc3ed44e002eb8a67ec2ce032b3ffb7a25182)
- Failed job/step: `deploy` / `Deploy Container Apps revisions`
- The authenticated run log shows that GitHub OIDC login succeeded before the
  deployment step continued.
- Cause: the workflow attempted to find the new revision by filtering
  `properties.template.revisionSuffix`. Azure returned that property as null,
  so the workflow produced an empty revision FQDN. The subsequent health probe
  repeatedly failed with `curl: (6) Could not resolve host: health`, and the
  step exited with code 6.
- Fix: [e28d6b0](https://github.com/nicolas-gls/Recipe-Website/commit/e28d6b06cd56e0c99f1d020d0c92403db8b78d75) derives the revision name from
  the known Container App name and 12-character SHA suffix, waits for
  `properties.fqdn`, and fails clearly if no FQDN is returned.
- Fixed deployment: [run 45498313994](https://github.com/nicolas-gls/Recipe-Website/actions/runs/45498313994)

## Earlier Azure setup incidents

Two earlier failures occurred during initial Azure setup rather than as
separately retained GitHub Actions runs:

1. GitHub OIDC initially failed because the federated credential used the
   ordinary repository subject while GitHub presented an ID-qualified subject.
   The credential was corrected to the ID-qualified `main` branch subject.
2. The first Container Apps environment was an express/legacy environment that
   rejected multiple revisions. It was recreated in Workload Profiles mode,
   with the existing Log Analytics workspace preserved.

The deployment history and the adapted fixes are recorded in
[`AI_USAGE.md`](https://github.com/nicolas-gls/Recipe-Website/blob/8c7fd63645115ec6304c39c472085a490e380b45/AI_USAGE.md)
and the final deployment instructions are in
[`README.md`](https://github.com/nicolas-gls/Recipe-Website/blob/8c7fd63645115ec6304c39c472085a490e380b45/README.md).
There are no separate GitHub run URLs for these two setup incidents because
they happened before the successful OIDC-authenticated deployment workflow was
operational.

## Evidence conclusion

The failed run demonstrates that the deployment gate stopped before a healthy
revision was promoted. The subsequent workflow correction produced a successful
CD run on the deployed commit, and the live verification confirmed healthy
public services, configured ingress, CORS, and Azure SQL settings.
