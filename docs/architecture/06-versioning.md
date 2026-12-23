# Versioning Strategy

> [Back to Architecture Overview](../../ARCHITECTURE.md) &nbsp;|&nbsp; [Open in Mermaid Live Editor](https://mermaid.live/edit#base64:eyJjb2RlIjogImdyYXBoIFREXG4gICAgUlZbUmVwbyBWZXJzaW9uIC0gVkVSU0lPTiBmaWxlXVxuICAgIEFWW0FnZW50IFZlcnNpb24gLSBmcm9udG1hdHRlciBwZXIgZmlsZV1cbiAgICBTVltTbmlwcGV0IFZlcnNpb24gLSBmcm9udG1hdHRlciBwZXIgZmlsZV1cbiAgICBQTFsyLXBsYXRmb3JtIGFnZW50IC0gYmFzZWQtb24gMS1nZW5lcmljXVxuICAgIFJWIC0tPnxNYWpvciBCcmVha2luZyAvIE1pbm9yIEZlYXR1cmVzIC8gUGF0Y2ggRml4ZXN8IFJWXG4gICAgQVYgLS0-fE1ham9yIEJlaGF2aW9yIC8gTWlub3IgU2VjdGlvbiAvIFBhdGNoIFRleHR8IEFWXG4gICAgU1YgLS0-fGJ1bXAgb24gY29udGVudCBjaGFuZ2V8IFNWXG4gICAgQVYgLS0-IFBMIiwgIm1lcm1haWQiOiB7InRoZW1lIjogImRlZmF1bHQifX0)

```mermaid
graph TD
    RV[Repo Version - VERSION file]
    AV[Agent Version - frontmatter per file]
    SV[Snippet Version - frontmatter per file]
    PL[2-platform agent - based-on 1-generic]

    RV -->|Major Breaking / Minor Features / Patch Fixes| RV
    AV -->|Major Behavior / Minor Section / Patch Text| AV
    SV -->|bump on content change| SV
    AV --> PL
```

**Beta rule:** during a beta series both `VERSION` and the top `CHANGELOG.md`
heading carry the exact pre-release identifier (`X.Y.Z-beta.N`); the heading
must match `VERSION`. A pre-release sorts below the stable target
(`X.Y.Z-beta.N` < `X.Y.Z`); only a stable `vX.Y.Z` tag closes the series and
allows a stable `VERSION`/heading. HACS integrations use `X.Y.Zb<N>` instead
(`agents/2-platform/hacs-release.md`).
