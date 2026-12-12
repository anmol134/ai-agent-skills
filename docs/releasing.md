# Release workflow

1. Select one skill with traceable authorship. Review source, notices, bundled data and redistribution rights. Keep the private inventory outside the checkout.
2. Copy only reviewed files into skills/. Replace local configuration and examples with synthetic fixtures. Review the staged file list, diffs and documentation for secrets, identities, paths and private assets.
3. Run the offline suite using CONTRIBUTING.md. Verify install, collision refusal, checkpoint restore, cache invalidation and removal in a temporary home. Record platform and interpreter.
4. Review CI pins, permissions and workflow triggers. Check the platform matrix on an approved remote repository before declaring hosted checks successful.
5. Update the changelog, limitations, benchmark scope and release notes. Obtain explicit approval of the final file set, copyright attribution and license. Replace the pending LICENSE notice only after license approval. Have the owner review the resulting final package.
6. Build the candidate archive using git archive against the reviewed commit, record its SHA-256 and inspect its contents. Publishing, tagging a remote release or pushing requires separate authorization.
