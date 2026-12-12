import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');
const clientDir = path.join(rootDir, 'src', 'client');
const distDir = path.join(rootDir, 'dist');

const indexHtml = fs.readFileSync(path.join(clientDir, 'index.html'), 'utf8');
const stylesHtml = fs.readFileSync(path.join(clientDir, 'styles.html'), 'utf8');
const appHtml = fs.readFileSync(path.join(clientDir, 'app.html'), 'utf8');

// Validate inline script syntax inside app.html
const scriptBodyMatch = appHtml.match(/<script>([\s\S]*?)<\/script>/i);
if (!scriptBodyMatch) {
  throw new Error('Could not find <script> block in src/client/app.html');
}
new Function(scriptBodyMatch[1]);

const bundled = indexHtml
  .replace('<?!= include("client/styles"); ?>', stylesHtml)
  .replace('<?!= include("client/app"); ?>', appHtml);

fs.mkdirSync(distDir, { recursive: true });
const outFile = path.join(distDir, 'index.html');
fs.writeFileSync(outFile, bundled, 'utf8');

console.log(`Built standalone preview: ${outFile} (${bundled.length} bytes)`);
