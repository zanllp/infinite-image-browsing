# vue

This template should help get you started developing with Vue 3 in Vite.

## Recommended IDE Setup

[VSCode](https://code.visualstudio.com/) + [Volar](https://marketplace.visualstudio.com/items?itemName=Vue.volar) (and disable Vetur) + [TypeScript Vue Plugin (Volar)](https://marketplace.visualstudio.com/items?itemName=Vue.vscode-typescript-vue-plugin).

## Type Support for `.vue` Imports in TS

TypeScript cannot handle type information for `.vue` imports by default, so we replace the `tsc` CLI with `vue-tsc` for type checking. In editors, we need [TypeScript Vue Plugin (Volar)](https://marketplace.visualstudio.com/items?itemName=Vue.vscode-typescript-vue-plugin) to make the TypeScript language service aware of `.vue` types.

If the standalone TypeScript plugin doesn't feel fast enough to you, Volar has also implemented a [Take Over Mode](https://github.com/johnsoncodehk/volar/discussions/471#discussioncomment-1361669) that is more performant. You can enable it by the following steps:

1. Disable the built-in TypeScript Extension
    1) Run `Extensions: Show Built-in Extensions` from VSCode's command palette
    2) Find `TypeScript and JavaScript Language Features`, right click and select `Disable (Workspace)`
2. Reload the VSCode window by running `Developer: Reload Window` from the command palette.

## Customize configuration

See [Vite Configuration Reference](https://vitejs.dev/config/).

## Project Setup

```sh
yarn
```

### Compile and Hot-Reload for Development

```sh
yarn dev
```


### Compile and Minify for Production, Deliver to Production Mode Resources

```sh
yarn build
```

Frontend PRs verify the production build in CI; you don't need to commit
`vue/dist/` or `javascript/index.js`. When frontend changes land on `main`,
the **Sync frontend build** workflow opens or updates one PR with those files.
It merges only the publisher App's PR, after a clean rebuild matches the
committed files and both the Vue and Python PR checks pass. No changes means
no PR. A failed check leaves the PR open.

In **Settings > Actions > General > Workflow permissions**, enable **Allow
GitHub Actions to create and approve pull requests**. The default token permissions
can stay read-only. Configure a private GitHub App installed only on this
repository with Contents and Pull requests read/write. Store its client ID in
`IIB_FRONTEND_APP_CLIENT_ID` and its key in the `IIB_FRONTEND_APP_PRIVATE_KEY`
secret of the `iib-frontend-publisher` environment, restricted to `main`.
To retry a sync, run the workflow on `main`.

### Lint with [ESLint](https://eslint.org/)

```sh
yarn lint
```
