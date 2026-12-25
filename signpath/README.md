# SignPath activation and release checklist

The Foundation application has been submitted. Approval, configuration and signed releases are pending. The GitHub switch is deliberately off. A successful preview does not establish signing approval.

## After the Foundation responds

1. Confirm that the approval covers **both repositories**, including the Inno Setup helper embedded by the installer. Enable MFA for everyone with source or signing access. Assign maintainers, reviewers and manual release approvers under the [policy](../README.md#code-signing-policy). Update the public policy and release notes with the confirmed attribution only after acceptance.
2. Install the [SignPath GitHub connector](https://docs.signpath.io/trusted-build-systems/github) for these two repositories only. Restrict the desktop policy to this repository, the Windows workflow and reviewed main builds. Require manual SignPath approval. Use a submitter token that cannot approve releases.
3. Import [artifact.xml](artifact.xml) in SignPath and validate it against the service schema and the unsigned workflow ZIP. Its root contains only XiphLoad.exe. The required version parameter is VERSION plus a fourth component of zero. Never sign unrelated dependencies.
4. In GitHub Settings → Environments → **signpath-release**, retain the main-only branch rule and owner review. Set the environment secret **SIGNPATH_API_TOKEN** directly in GitHub. Set environment variables **SIGNPATH_ORGANIZATION_ID**, **SIGNPATH_PROJECT_SLUG**, **SIGNPATH_SIGNING_POLICY_SLUG**, **SIGNPATH_ARTIFACT_CONFIGURATION_SLUG** and **SIGNPATH_PUBLISHER_SUBJECT**. Obtain the complete expected Authenticode certificate subject independently from SignPath. Never include tokens or private links in commits, chat, issues, logs or workflow inputs.
5. Follow the [setup checklist](https://github.com/aditya-del-ctrl/XiphLoad-Setup/blob/main/signpath/README.md) before enabling automatic handoff. To trigger setup automatically, add **SETUP_DISPATCH_TOKEN** only to the desktop signpath-release environment. Use an expiring fine-grained GitHub credential restricted to XiphLoad-Setup with Actions write and no contents write. This permission can manage other workflows in that repository too. Omit it for manual setup dispatch with no extra credential.
6. After review, set the **repository variable** SIGNPATH_ENABLED to true in each approved repository. Set it back to false to stop new requests. Cancel pending runs separately and revoke compromised credentials at the provider.

## Release

- For the initial signed build, run **Windows** from main and select **sign**. Subsequent numeric VERSION increases pushed to main request signing when enabled. Keep pyproject.toml, package metadata, windows-version.txt and the setup version in sync. Pull requests and ordinary pushes do not sign.
- Check GitHub environment requests and the SignPath approval queue. Review the source commit and upstream artifacts. A signing request waits up to two hours after GitHub review. The signed output must be timestamped and validate with the expected publisher and product metadata.
- The XiphLoad-signed artifact contains the desktop EXE and SHA256SUMS.txt. Automatic handoff uses the run ID only. Without a dispatch credential, run **Setup** from its main branch with that successful Windows run ID. Use the signed artifact before it expires.
- Test the signed app, installer and removal on a clean Windows system enforcing Smart App Control. Verify third-party licensing and signatures as needed. Publish reviewed artifacts separately with a Code signing policy link. Neither workflow automatically publishes a GitHub release or replaces existing previews.
