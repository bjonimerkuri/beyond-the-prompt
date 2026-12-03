# Third-party notices

## Redistributed source

`apps/dashboard/components/ui/button.tsx` adapts the shadcn/ui new-york-v4 Button. Copyright (c) 2023 shadcn. The local version changes the default variant, native button type and class mapping. Preserve the [upstream MIT text](../LICENSES/shadcn-ui-MIT.txt) with this code. [Compared upstream source](https://github.com/shadcn-ui/ui/blob/6d83e152aab22f1dd7b39e7be82f2243a94943c2/apps/v4/registry/new-york-v4/ui/button.tsx).

## Dependencies and build assets

The source release includes dependency references, integrity-locked npm package metadata and pinned Python versions. Consumers fetch third-party packages from their registries under their respective licenses. The [npm lockfile](../apps/dashboard/package-lock.json) carries package-specific declarations. The [Python dependency inventory](DEPENDENCY_LICENSES.md) records the installed distribution metadata.

Lucide icons and browser fonts resolve at install or on the workstation. No font binaries, upstream icons as standalone assets, dependency archives, wheels, browser builds, Docker base images or generated frontend bundles ship here. The screenshots are original captures of the lab using synthetic data. The icons rendered in those captures come from Lucide; see the [included icon notice](../LICENSES/lucide-react.txt). [Lucide license](https://lucide.dev/license).

The npm closure includes, among others, Apache-2.0, MIT, MPL-2.0, LGPL-3.0-or-later and CC-BY-4.0 declarations. Packaging dependencies or compiled output separately would require a distribution-specific review. Preserve required notices and attributions and evaluate applicable Apache NOTICE, MPL source availability, LGPL library and relinking obligations, and CC-BY attribution for the exact components shipped.

## Research references

OWASP LLM risk names and MITRE ATLAS concepts are referenced for taxonomy mapping. The methodology uses original explanations and links to the published references. The portfolio identifies five study subjects and their pinned revisions and includes original summaries. Upstream code, docs excerpts, artwork, figures, target patches and test traces are outside the source distribution. LibreChat's root MIT text and ISC declarations in selected package manifests are recorded for any future review of its code redistribution.

Original project code and documentation are licensed under the [MIT License](../LICENSE), copyright © 2026 Bjoni Merkuri. Third-party material retains its applicable terms.
