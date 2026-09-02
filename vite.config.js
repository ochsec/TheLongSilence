import { defineConfig, searchForWorkspaceRoot } from 'vite';
import { realpathSync } from 'node:fs';

/* A worktree symlinks node_modules to the main checkout, and Vite resolves the
   link to its real path before checking its serving allow-list — so three's
   Draco decoder came back 403 and the cabin kit silently fell back to
   primitives. Allow the real node_modules explicitly. */
const nm = (() => { try { return realpathSync('node_modules'); } catch { return 'node_modules'; } })();

export default defineConfig({
  server: {
    host: '0.0.0.0', port: 5173,
    fs: { allow: [searchForWorkspaceRoot(process.cwd()), nm] },
  },
  build: {
    target: 'es2020',
    assetsInlineLimit: 0,
  },
});
