import { NextRequest, NextResponse } from 'next/server';

export const runtime = 'nodejs';

const TARGET = process.env.LANGCHAIN_BOT_URL ?? 'http://langchain-bot:8000';
// Укажите реальный префикс вашего роута в App Router (если есть)
const PROXY_PREFIX = ''; // Пустой префикс, так как запросы идут напрямую к /api/

function joinPath(a: string, b: string) {
  const a1 = a.endsWith('/') ? a.slice(0, -1) : a || '';
  const b1 = b.startsWith('/') ? b : '/' + b;
  return a1 + b1;
}

function cookiesFromHeaders(headers: Headers): string[] {
  const anyHeaders = headers as any;
  const arr: string[] =
    (typeof anyHeaders.getSetCookie === 'function'
      ? anyHeaders.getSetCookie()
      : null) ??
    (() => {
      const raw = headers.get('set-cookie');
      if (!raw) return [];
      return raw.split(/,(?=[^;]+?=)/g).map(s => s.trim());
    })();
  return arr.filter(Boolean);
}

function parseSetCookie(header: string) {
  const parts = header.split(';').map(p => p.trim());
  const [namePart, ...restNameParts] = parts[0].split('=');
  const name = namePart;
  const value = restNameParts.join('=');

  const options: Record<string, any> = {};
  for (let i = 1; i < parts.length; i++) {
    if (!parts[i]) continue;
    const idx = parts[i].indexOf('=');
    const k = (idx === -1 ? parts[i] : parts[i].slice(0, idx)).trim().toLowerCase();
    const v = idx === -1 ? undefined : parts[i].slice(idx + 1).trim();

    switch (k) {
      case 'path': options.path = v || '/'; break;
      case 'domain': options.domain = v; break;
      case 'max-age': { const n = v ? parseInt(v, 10) : NaN; if (!Number.isNaN(n)) options.maxAge = n; break; }
      case 'expires': { if (v) { const d = new Date(v); if (!isNaN(d.getTime())) options.expires = d; } break; }
      case 'secure': options.secure = true; break;
      case 'httponly': options.httpOnly = true; break;
      case 'samesite': { if (v) { const vv = v.toLowerCase(); if (vv === 'lax' || vv === 'strict' || vv === 'none') options.sameSite = vv; } break; }
      default: if (v === undefined) options[k] = true; else options[k] = v;
    }
  }
  if (!('path' in options)) options.path = '/';
  return { name, value, options };
}

function stripOrFixDomain(opts: Record<string, any>, requestHost: string | null) {
  if (!requestHost) { delete opts.domain; return; }
  const reqHostNoPort = requestHost.split(':')[0]; // <-- убираем порт
  if (opts.domain) {
    const cookieDomain = String(opts.domain).replace(/^\./, '').toLowerCase();
    const reqHost = reqHostNoPort.toLowerCase();
    if (cookieDomain !== reqHost && !reqHost.endsWith('.' + cookieDomain)) {
      delete opts.domain; // делаем host-only
    }
  }
}

function enforceSecureForSameSiteNone(opts: Record<string, any>) {
  if (opts.sameSite === 'none' && !opts.secure) opts.secure = true;
}

function stripHopByHop(h: Headers) {
  const hop = [
    'connection','keep-alive','proxy-authenticate','proxy-authorization',
    'te','trailers','transfer-encoding','upgrade'
  ];
  for (const k of hop) h.delete(k);
}

async function proxy(req: NextRequest) {
  const url = new URL(req.url);
  const base = new URL(TARGET);
  const upstream = new URL(base.origin);

  // Срезаем префикс роута, чтобы не уезжал /api/proxy в апстрим
  const incomingPath = url.pathname.startsWith(PROXY_PREFIX)
    ? url.pathname.slice(PROXY_PREFIX.length) || '/'
    : url.pathname;

  upstream.pathname = joinPath(base.pathname, incomingPath);
  upstream.search = url.search;

  const headers = new Headers(req.headers);
  headers.delete('host');
  headers.delete('content-length'); // <-- пусть undici посчитает сам
  stripHopByHop(headers);
  headers.set('X-Forwarded-Host', req.headers.get('host') ?? '');
  headers.set('X-Forwarded-Proto', url.protocol.replace(':', ''));
  if (req.ip) headers.set('X-Forwarded-For', req.ip);

  const hasBody = !(req.method === 'GET' || req.method === 'HEAD');
  const init: RequestInit & { duplex?: 'half' } = {
    method: req.method,
    headers,
    body: hasBody ? (req.body as any) : undefined,
    redirect: 'manual',
    // Для стримового тела в Node/undici:
    ...(hasBody ? { duplex: 'half' } : {}),
  };

  const upstreamRes = await fetch(upstream, init);

  const resHeaders = new Headers(upstreamRes.headers);
  stripHopByHop(resHeaders);
  resHeaders.delete('set-cookie'); // куки поставим через API

  const final = new NextResponse(upstreamRes.body, {
    status: upstreamRes.status,
    headers: resHeaders,
  });

  const setCookies = cookiesFromHeaders(upstreamRes.headers);
  const reqHost = req.headers.get('host');

  for (const sc of setCookies) {
    const { name, value, options } = parseSetCookie(sc);
    stripOrFixDomain(options, reqHost);
    enforceSecureForSameSiteNone(options);
    final.cookies.set(name, value, options);
  }

  return final;
}

export async function GET(req: NextRequest)  { return proxy(req); }
export async function POST(req: NextRequest) { return proxy(req); }
export async function PATCH(req: NextRequest){ return proxy(req); }
export async function DELETE(req: NextRequest){ return proxy(req); }
// Рекомендуется добавить:
export async function HEAD(req: NextRequest)  { return proxy(req); }
export async function OPTIONS(req: NextRequest){ return proxy(req); }
