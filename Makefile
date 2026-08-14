.PHONY: test audit install install-codex install-claude check-sync

test:
	./scripts/test.sh

audit:
	./scripts/audit_repository.sh

install:
	./scripts/install.sh --target all

install-codex:
	./scripts/install.sh --target codex

install-claude:
	./scripts/install.sh --target claude

check-sync:
	./scripts/check_sync.sh --target all
