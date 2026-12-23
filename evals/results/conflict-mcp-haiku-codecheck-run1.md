# Prompt test suite — conflict-mcp-haiku-codecheck-run1

- Date: 2026-12-15 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/modelcontextprotocol/typescript-sdk at `each case's merge commit` · code check
- Tokens: 0 in, 0 out (0 calls)
- **Passed 0/7**
- Replay cases (7): mean recall **0.00**, mean precision **0.00** (pass = recall ≥ 0.6); lenient precision 0.00; recall incl. 'check' files 0.00; files marked edit 10.0

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| M1 | replay (9 files, issue) | [v2] Should raise error at build time if zod outputSchema is not consistent with the structuredContent type

### What happened?
I created a tool that outputs a structured content like:
```
  server.registerTool(
    'ping',
    {
      description: 'Returns a string pong with a timestamp',
      outputSchema: z.object({data: z.string()}) // <---- Wrong return type, should be simply z.string()!
    },
    async () => {
      const str = `Pong at ${new Date()}`
      return {
        content: [{ type: 'text', text: str }], // It seems to be added automatically by the library, but typescript complains if only structuredContent is present
        structuredContent: str
      };
    }
  );
```
Using only static analysis, we can directly see that this won't work, since `outputSchema` expects an object but `structuredContent` outputs a string… and indeed, at runtime this produces an error. Yet, I'd love this kind of error to be catched at build time, with a proper Typescript error.
### What did you expect?
An error.
### Code to reproduce
```TypeScript
  server.registerTool(
    'ping',
    {
      description: 'Returns a string pong with a timestamp',
      outputSchema: z.object({data: z.string()}) // <---- Wrong return type, should be simply z.string()!
    },
    async () => {
      const str = `Pong at ${new Date()}`
      return {
        content: [{ type: 'text', text: str }], // It seems to be added automatically by the library, but typescript complains if only structuredContent is present
        structuredContent: str
      };
    }
  );
```
### SDK version
2.0.0
### Area
Server | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `skills/mcp-typescript-sdk-upgrade-to-v2/references/packaging-runtime.md`, `skills/mcp-typescript-sdk-upgrade-to-v2/references/server-registration.md`, `packages/codemod/src/migrations/v1-to-v2/mappings/contextPropertyMap.ts`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CallToolResult/result-with-array-structured-content.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CallToolResult/result-with-structured-content.json` |
| M2 | replay (2 files, issue) | Unconditional `prompt=consent` (when `offline_access` in scope) blocks OAuth in Entra tenants with user consent disabled + admin consent granted

## Symptom
`packages/client/src/client/auth.ts`, in `startAuthorization`:
```js
if (scope?.split(' ').includes('offline_access')) {
    authorizationUrl.searchParams.append('prompt', 'consent');
}
```
In enterprise Entra tenants where:
- User consent is disabled (Microsoft's recommended default)
- Admin consent granted tenant-wide for the app (AllPrincipals OAuth2PermissionGrant present)
`prompt=consent` bypasses the existing admin grants and forces Entra to show the consent screen. Non-admin users hit `AADSTS90095: Admin consent is required` on every reconnect.  Unrecoverable, since the admin already consented. Approving the resulting admin-consent request does not change tenant state; the next connect triggers another same consent request.
Verified in our tenant against a Microsoft-hosted MCP server (WorkIQ Mail Tool): manually removing `&prompt=consent` from the SDK-generated authorize URL and continuing the flow returns tokens immediately, no consent screen. Grants are respected; the SDK-added parameter is the sole blocker.
## Repro
Cline (using this SDK): blocks with AADSTS90095:
```
https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize
  ?response_type=code
  &client_id=<redacted>
  &redirect_uri=http://127.0.0.1:1456/mcp/oauth/callback
  &scope=<resource>/.default+openid+profile+offline_access
  &prompt=consent   ← added by SDK, sole blocker
  &resource=<resource>
```
The `&prompt=consent` in this URL is what the SDK code shown above appends.  Removing it manually (per the Symptom section above) returns tokens with no consent screen - confirming it as the sole blocker.
## Fix
Drop the unconditional add.
**Spec basis:**  OIDC Core §11's `prompt=consent` obligation is on the authorization server, not the client.  §11 notes that `prompt=consent` "can be used" by the AS - not required to be sent by the client.  #681 introduced the client-side add as a defensive measure; the underlying spec doesn't ask for it.
**Precedent:** Azure CLI, VS Code, and other established OAuth clients requesting `offline_access` against Entra don't force the `prompt=consent` parameter client-side and operate correctly in the same enterprise-tenant configuration where this SDK currently breaks.
Downstream clients that want to force re-consent for a specific high-risk flow can add the parameter themselves at the call site.
## Impact
Blocks every non-admin end-user in enterprise Entra tenants for any MCP server the client OAuths against.
## Related:
- anthropics/claude-code#94804 (client-side symptom report; wrong repo for the fix)
- #1958 (open PR; only de-dupes the parameter, still emits it every time)
- #681 (original PR that introduced this behavior) | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-list-changed-notifications-only.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CancelledNotification/user-requested-cancellation.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CancelledNotificationParams/user-requested-cancellation.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/InputRequiredResult/input-required-result-with-request-state-only.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-all-notifications.json` |
| M3 | replay (5 files, issue) | Stateless 405 response omits the Allow header

`createMcpHandler` (legacy stateless fallback) answers non-`POST` requests with `405` but no `Allow` header, which [RFC 9110 §15.5.6](https://www.rfc-editor.org/rfc/rfc9110#section-15.5.6) requires.
`WebStandardStreamableHTTPServerTransport.handleUnsupportedRequest()` already sets it (`Allow: GET, POST, DELETE`).
**Expected:** `Allow: POST` on the stateless `405`.
`@modelcontextprotocol/server` 2.3.1, Node 24.19.0 | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/server/test/server/legacyStatelessFallback.test.ts`, `examples/stateless-legacy/server.ts`, `packages/server-legacy/src/auth/middleware/allowedMethods.ts`, `packages/server-legacy/test/auth/middleware/allowedMethods.test.ts`, `packages/server/test/server/createMcpHandlerStatelessLiteral.test.ts` |
| M4 | replay (2 files, issue) | use of @hono/node-server v1 results in GHSA-rmxm-3fg6-px4f

Given all packages are currently dependent on `@hono/node-server@^1.19.9` ([here](https://github.com/modelcontextprotocol/typescript-sdk/blob/9bc40e903fde15534ec06ff4c1347d47000dbe16/pnpm-workspace.yaml#L43)) they're pulling in a version that has https://github.com/honojs/node-server/security/advisories/GHSA-rmxm-3fg6-px4f
Is there a plan to move up to `@hono/node-server@^2`?  https://github.com/honojs/node-server/releases/tag/v2.0.0 suggests the only breaking changes are dropping Node v18 support (which already seems to be true for the packages in this repo) and the removal of a "vercel adapter" (sic) (and I can't find any trace of that being used in this repo) | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/server-legacy/src/auth/middleware/allowedMethods.ts`, `packages/server-legacy/test/auth/middleware/allowedMethods.test.ts`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/completions-minimum-baseline-support.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-all-notifications.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-list-changed-notifications-only.json` |
| M5 | replay (3 files, issue) | [v2] outputSchema whose root is a $ref (zod .meta({ id })) is taken for a non-object: on 2025 connections an object result is wrapped as { result }

The following is AI-written (Claude Opus 5.5). It found this while serving an API's operations as MCP tools, reduced it to the repro below, and checked it on the versions named.
### Versions
`@modelcontextprotocol/server` 2.3.1 and `@modelcontextprotocol/client` 2.3.1 (latest), zod 4.6.7, Node 26.11.1. `isProvablyObjectShapedRoot` on `main` is unchanged since 2.3.1.
### What happens
zod 4 writes a named schema (`z.object({...}).meta({ id: "Note" })`) with its root as a same-document `$ref`: `{"$ref":"#/$defs/Note","$defs":{"Note":{"type":"object",...}}}`. As a tool's `outputSchema`, that root is taken for a non-object. On a 2025-11-25 connection the SDK advertises it wrapped as `{type:"object", properties:{result:…}}` and returns the tool's object result as `{"result":{...}}`. The same schema written inline is not wrapped, and neither is either schema on 2026-07-28. A raw 2025-06-18 session gets the same wrap.
`standardSchemaToJsonSchema(schema, "output")` adds `type: "object"` only when `isProvablyObjectShapedRoot` holds, and that does not follow `$ref` (its doc comment says so). `rev2025Codec` then wraps every root whose `type` is not `"object"`. It is not zod-specific: `fromJsonSchema({ $ref: "#/$defs/Note", $defs })` is wrapped too, while `fromJsonSchema({ type: "object", $ref: "#/$defs/Note", $defs })` is not.
### Repro
`package.json`:
```json
{ "type": "module", "dependencies": { "@modelcontextprotocol/server": "2.3.1", "@modelcontextprotocol/client": "2.3.1", "zod": "4.6.7" } }
```
`repro.mjs`:
```js
import { McpServer, createMcpHandler } from "@modelcontextprotocol/server";
import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
import { z } from "zod";
// The same object schema twice: once named (zod writes its root as {"$ref":"#/$defs/Note"}), once inline.
const named = z.object({ id: z.string(), body: z.string() }).meta({ id: "Note" });
const inline = z.object({ id: z.string(), body: z.string() });
const handler = createMcpHandler(() => {
	const server = new McpServer({ name: "repro", version: "1.0.0" });
	const answer = async () => ({ content: [], structuredContent: { id: "n1", body: "hello" } });
	server.registerTool("named", { outputSchema: named }, answer);
	server.registerTool("inline", { outputSchema: inline }, answer);
	return server;
});
const fetch = (url, init) => handler.fetch(new Request(url, init));
for (const mode of [{ pin: "2026-07-28" }, "legacy"]) {
	const client = new Client({ name: "repro", version: "1.0.0" }, { versionNegotiation: { mode } });
	await client.connect(new StreamableHTTPClientTransport(new URL("http://repro.test/mcp"), { fetch }));
	const { tools } = await client.listTools();
	for (const name of ["named", "inline"]) {
		const result = await client.callTool({ name, arguments: {} });
		console.log(`${client.getNegotiatedProtocol | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/core-internal/test/corpus/fixtures/2025-11-25/ListToolsRequest/list-tools.json`, `packages/core-internal/test/corpus/fixtures/2025-11-25/ListToolsResult/list-tools-result.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CallToolResult/result-with-array-structured-content.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CallToolResult/result-with-structured-content.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/CreateMessageRequestParams/follow-up-with-tool-results.json` |
| M6 | replay (3 files, issue) | v2: preserve forwarded notification params and support modern low-level serving

## Problem
In v2 (`@modelcontextprotocol/server` 2.3.1), a gateway can serve requests through the public SDK but cannot faithfully forward change notifications to modern clients. There is also no public way to bind a manually connected `Server` to the modern protocol revision that its transport has classified.
### Notification params are discarded
```ts
import { createMcpHandler, InMemoryServerEventBus, Server } from '@modelcontextprotocol/server';
const bus = new InMemoryServerEventBus();
const handler = createMcpHandler(
  () => new Server({ name: 'gateway', version: '1' }, {
    capabilities: { tools: { listChanged: true } }
  }),
  { bus }
);
// Serve handler.fetch, and open a 2026-07-28 subscriptions/listen stream
// with notifications: { toolsListChanged: true }.
bus.publish({ kind: 'tools_list_changed' });
```
`ServerEvent` carries only the event kind (and a URI for resource updates). There is nowhere to put a forwarded notification's `_meta` or extension params. The listen router reconstructs the notification, so only its locally stamped subscription ID reaches the client. Direct stdio serving preserves the original fields. Gateways need to preserve custom metadata and extension params while replacing the upstream subscription ID with the downstream subscription ID.
### A classified modern request is rejected before dispatch
```ts
import {
  Server, PerRequestHTTPServerTransport, classifyInboundRequest,
  PROTOCOL_VERSION_META_KEY, CLIENT_INFO_META_KEY, CLIENT_CAPABILITIES_META_KEY
} from '@modelcontextprotocol/server';
const version = '2026-07-28';
const body = {
  jsonrpc: '2.0', id: 1, method: 'tools/list',
  params: { _meta: {
    [PROTOCOL_VERSION_META_KEY]: version,
    [CLIENT_INFO_META_KEY]: { name: 'client', version: '1' },
    [CLIENT_CAPABILITIES_META_KEY]: {}
  } }
};
const route = classifyInboundRequest({
  httpMethod: 'POST', protocolVersionHeader: version,
  mcpMethodHeader: body.method, body
});
if (route.kind !== 'modern') throw new Error('Expected modern');
const server = new Server({ name: 'gateway', version: '1' }, {
  supportedProtocolVersions: [version], capabilities: { tools: {} }
});
server.setRequestHandler('tools/list', () => ({ tools: [] }));
const transport = new PerRequestHTTPServerTransport({ classification: route.classification });
await server.connect(transport);
const response = await transport.handleMessage(route.message);
console.log(response.status, await response.json());
await server.close();
```
Expected: the handler runs and returns tools. Actual: HTTP 400 / `-32022`, with both `supported` and `requested` naming `2026-07-28`. The error callback reports that the instance serves `2025-11-25`. The high-level serving paths set the negotiated revision through package-internal machinery, which a consumer of the documented low-level building blocks cannot use.
A small fix could retain typed params on `ServerEvent` and provide  | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-list-changed-notifications-only.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/tools-list-changed-notifications.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/prompts-list-changed-notifications.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-subscription-to-individual-resource-updates-only.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ServerCapabilities/resources-all-notifications.json` |
| M7 | replay (1 files, issue) | [v2] Resource update({ title }) leaves list response titles unchanged

### What happened?
Calling `update({ title: 'New title' })` on a registered resource or resource template changes the handle's `title`, but subsequent list requests still return the original title. This reproduces with the client's response cache bypassed.
For a server that updates a document's display title after registration, a client fetching the resource list continues to receive the old title.
\| Value after `update({ title: 'New title' })` \| Actual \|
\| --- \| --- \|
\| `resource.title` \| `New title` \|
\| `resources/list` entry's `title` \| `Old title` \|
\| `template.title` \| `New title` \|
\| `resources/templates/list` entry's `title` \| `Old title` \|
If the registration config has no initial title, the updated title is missing from the list response instead. I found this through source inspection and a minimal SDK reproduction; this is not a production incident report.
### What did you expect?
After `update({ title: 'New title' })`, the corresponding entry in `resources/list` or `resources/templates/list` should have `title: 'New title'`, consistent with the registered handle.
### Code to reproduce
On the source checkout below, run `pnpm install --frozen-lockfile`, save this as `test/integration/test/resourceTitle.issue-repro.test.ts`, then run:
```sh
pnpm --filter @modelcontextprotocol/test-integration exec vitest run test/resourceTitle.issue-repro.test.ts
```
```ts
import { Client, InMemoryTransport } from '@modelcontextprotocol/client';
import { McpServer, ResourceTemplate } from '@modelcontextprotocol/server';
import { expect, test } from 'vitest';
test('updated resource titles reach list responses', async () => {
    const server = new McpServer({ name: 'repro', version: '1' });
    const client = new Client({ name: 'repro-client', version: '1' });
    const resource = server.registerResource('config', 'config://app', { title: 'Old title' },
        async uri => ({ contents: [{ uri: uri.href, text: 'config' }] }));
    const template = server.registerResource('docs', new ResourceTemplate('docs://{id}', { list: undefined }),
        { title: 'Old title' }, async uri => ({ contents: [{ uri: uri.href, text: 'doc' }] }));
    const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
    await server.connect(serverTransport);
    await client.connect(clientTransport);
    try {
        resource.update({ title: 'New title' });
        template.update({ title: 'New title' });
        const { resources } = await client.listResources(undefined, { cacheMode: 'bypass' });
        const { resourceTemplates } = await client.listResourceTemplates(undefined, { cacheMode: 'bypass' });
        console.log({ handleTitle: resource.title, listedTitle: resources[0]?.title,
            templateHandleTitle: template.title, listedTemplateTitle: resourceTemplates[0]?.title });
        expect.soft(resources[0]?.title).toBe('New title');
        expect.soft(resourceTemplates[0]? | **FAIL** | fell back to keyword: ['AI prediction unavailable for claude / claude-haiku-5-5 (Input exceeds the analysis size limit). Showing keyword matches on file paths instead.'] | `packages/core-internal/test/corpus/fixtures/2026-07-28/ListResourceTemplatesResultResponse/list-resource-templates-result-response.json`, `packages/core-internal/test/corpus/fixtures/2025-11-25/ListResourceTemplatesResult/list-templates-result.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ListResourceTemplatesRequest/list-resource-templates-request.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ListResourceTemplatesResult/resource-templates-list-with-cursor-and-ttl.json`, `packages/core-internal/test/corpus/fixtures/2026-07-28/ListResourcesResultResponse/list-resources-result-response.json` |

M1 missed: `packages/server/package.json`, `packages/server/src/index.ts`, `packages/server/src/server/mcp.ts`, `packages/server/test/server/lazyToolSchemaConversion.test.ts`, `packages/server/test/server/mcp.compat.test.ts`, `pnpm-lock.yaml`, `test/e2e/scenarios/standard-schema.test.ts`, `test/e2e/scenarios/tools.test.ts`, `test/integration/test/server/mcp.test.ts`

M2 missed: `packages/client/src/client/auth.ts`, `packages/client/test/client/auth.test.ts`

M3 missed: `packages/server/src/server/createMcpHandler.ts`, `packages/server/test/server/createMcpHandler.test.ts`, `test/e2e/requirements.ts`, `test/e2e/scenarios/hosting-entry-http.test.ts`

M4 missed: `pnpm-lock.yaml`, `pnpm-workspace.yaml`

M5 missed: `packages/core-internal/src/util/standardSchema.ts`, `test/e2e/requirements.ts`, `test/e2e/scenarios/jsonschema.test.ts`

M6 missed: `packages/server/src/server/perRequestTransport.ts`, `packages/server/src/server/server.ts`, `packages/server/src/server/serverEventBus.ts`

M7 missed: `packages/server/src/server/mcp.ts`
