# Local preview with made-up data: no API calls, nothing written to assets/.
PREVIEW := preview

.PHONY: preview clean

preview:
	@PROFILE_FAKE=1 PROFILE_OUT=$(PREVIEW)/assets python3 .github/scripts/generate_profile.py
	@PROFILE_FAKE=1 PROFILE_OUT=$(PREVIEW)/assets python3 .github/scripts/connect4.py
	@{ echo '<!DOCTYPE html><meta charset="utf-8"><title>profile preview</title>'; \
	   echo '<style>body{margin:40px;background:#fff}@media(prefers-color-scheme:dark){body{background:#0d1117}}img{margin:8px 0}</style>'; \
	   grep -v komarev README.md; \
	   echo '<p align="center"><img src="assets/flames.svg" width="640" alt="flame stages"/></p>'; } > $(PREVIEW)/index.html
	@echo "preview: $(PREVIEW)/index.html"
	@xdg-open $(PREVIEW)/index.html >/dev/null 2>&1 || true

clean:
	rm -rf $(PREVIEW)
