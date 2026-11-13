import {readFileSync} from 'node:fs';
export const API_URL = (process.env.FISC_API_URL ?? 'http://127.0.0.1:8003').replace(/\/$/, '');
export const CONTRACT = process.env.FISC_CONTRACT_VERSION ?? '1.0';
export function required(name: string): string { const value = process.env[name]?.trim(); if (!value) throw new Error(`Configure ${name}; nenhum segredo está no código.`); return value; }
export function apiHeaders(apiKey?: string): Record<string, string> { return {'Accept':'application/json','X-Core-Contract-Version': CONTRACT, ...(apiKey ? {'X-API-Key': apiKey} : {})}; }
export async function readResponse(response: Response): Promise<any> { const text = await response.text(); if (!response.ok) throw new Error(`HTTP ${response.status}: ${text.slice(0,500)}`); return text ? JSON.parse(text) : {}; }
export function incident(): any { const payload=readFileSync(new URL('../../fixtures/nfe_valida.xml', import.meta.url), 'utf8'); return {description:'NF-e sintética rejeitada por cStat 204 após timeout no envio', payload, locale:'pt-BR'}; }
export function print(label: string, value: unknown): void { console.log(`\n== ${label} ==\n${JSON.stringify(value, null, 2)}`); }
export async function mcpBody(response: Response): Promise<any> { const text = await response.text(); if (!response.ok) throw new Error(`HTTP ${response.status}: ${text.slice(0,400)}`); if (!response.headers.get('content-type')?.includes('text/event-stream')) return text ? JSON.parse(text) : {}; const line = text.split('\n').find((item) => item.startsWith('data:')); if (!line) throw new Error('resposta MCP SSE sem evento data'); return JSON.parse(line.slice(5).trim()); }
