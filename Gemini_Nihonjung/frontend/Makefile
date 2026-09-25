.PHONY: dev install lint typecheck help

help:
	@echo "make dev       - run Vite dev server (port = VITE_DEV_PORT in .env, default 5173)"
	@echo "make install   - pnpm install"
	@echo "make lint      - tsc --noEmit"

install:
	pnpm install

dev:
	pnpm run dev

lint:
	pnpm run typecheck
