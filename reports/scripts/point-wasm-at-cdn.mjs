import fs from "node:fs";
import path from "node:path";

// Cloudflare Pages rejects any uploaded file larger than 25 MiB.
// Evidence ships DuckDB wasm files of about 33 MiB and 38 MiB, so the
// built site loads the matching 1.32.0 files from jsDelivr instead.
const version = "1.32.0";
const chunks = path.resolve("build/_app/immutable/chunks");
const assets = path.resolve("build/_app/immutable/assets");

for (const name of ["duckdb-eh", "duckdb-mvp"]) {
  const chunk = fs.readdirSync(chunks).find((file) => file.startsWith(`${name}.`) && file.endsWith(".js"));
  if (!chunk) {
    throw new Error(`DuckDB chunk for ${name} was not found`);
  }
  const url = `https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@${version}/dist/${name}.wasm`;
  fs.writeFileSync(path.join(chunks, chunk), `const a=${JSON.stringify(url)};export{a as default};\n`);
}

for (const file of fs.readdirSync(assets)) {
  if (file.startsWith("duckdb-") && file.endsWith(".wasm")) {
    fs.unlinkSync(path.join(assets, file));
  }
}
