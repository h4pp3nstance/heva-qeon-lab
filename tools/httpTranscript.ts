/**
 * Transkrip HTTP/1.1 polos untuk kanal auth/login pembanding (port 50001,
 * `/client/title-extras`, `/client/report`, `/client/monthly-pass`).
 *
 * Kanal ini BUKAN protokol game yang diobfuscate; memberi makan byte-nya ke
 * decoder game menghasilkan paket palsu (mis. "proto=0x019a len=3437"). Modul
 * ini tidak membongkar kripto apa pun — hanya membaca HTTP/1.1 apa adanya dan
 * mencetak ringkasan per request/response. Body dibatasi preview pendek
 * (satu baris, `\r\n` dihilangkan, maks 160 byte).
 */
export type HttpLine = string;

export type HttpTiming = (off: number) => number;

const METHODS = ['GET', 'POST', 'PUT', 'HEAD', 'OPTIONS', 'PATCH', 'DELETE'];

/** True bila buffer reassembled menyerupai HTTP/1.1 mendatar (request atau response). */
export function looksLikeHttp(buf: Buffer): boolean
{
    if (buf.length < 8) return false;
    const head = buf.subarray(0, 32).toString('latin1');
    return /^(GET|POST|PUT|HEAD|OPTIONS|PATCH|DELETE) \//.test(head) || head.startsWith('HTTP/1.');
}

const findDoubleCRLF = (buf: Buffer, from: number) => {
    const idx = buf.indexOf('\r\n\r\n', from, 'latin1');
    return idx === -1 ? -1 : idx + 4;
};

const contentLength = (header: string) => {
    const m = /content-length:\s*(\d+)/i.exec(header);
    return m ? Number(m[1]) : 0;
};

/** Body preview satu baris, dibatasi; JSON tetap JSON (tidak pretty-print). */
function bodyPreview(body: Buffer, max = 160): string
{
    if (body.length === 0) return '';
    const slice = body.subarray(0, max).toString('latin1').replace(/[\r\n]+/g, ' ').trim();
    return slice.length < body.length ? `${slice}…(+${body.length - slice.length}B)` : slice;
}

/**
 * Pecah reassembled stream menjadi baris transkrip `t=<detik> …`.
 * `at(off)` memberi offset byte → detik (mis. `off => tsAt(r, off)`).
 * Gagal parse di tengah → berhenti dengan baris `# HTTP: …` (bukan melempar).
 */
export function httpTranscript(buf: Buffer, at: HttpTiming, maxBlocks = 400): HttpLine[]
{
    const lines: HttpLine[] = [];
    let off = 0;
    let blocks = 0;

    while (off < buf.length && blocks < maxBlocks)
    {
        const rest = buf.subarray(off).toString('latin1');
        const isRequest = /^(GET|POST|PUT|HEAD|OPTIONS|PATCH|DELETE) /.test(rest);
        const isResponse = rest.startsWith('HTTP/1.');
        if (!isRequest && !isResponse) break;

        const headEnd = findDoubleCRLF(buf, off);
        if (headEnd === -1) { lines.push(`# HTTP: header tidak lengkap di offset ${off} (${buf.length - off} byte tersisa)`); return lines; }

        const head = buf.subarray(off, headEnd).toString('latin1');
        const first = head.split('\r\n', 1)[0];
        const bodyLen = contentLength(head);
        const bodyEnd = Math.min(buf.length, headEnd + bodyLen);
        const body = buf.subarray(headEnd, bodyEnd);
        const t = at(off).toFixed(3).padStart(9);

        if (isRequest)
        {
            const [method, target] = first.split(' ');
            lines.push(`t=${t} HTTP→ ${method} ${target} (${bodyLen} B)`);
        }
        else
        {
            lines.push(`t=${t} HTTP← ${first} (${bodyLen} B)`);
        }
        const preview = bodyPreview(body);
        if (preview) lines.push(`t=${t} HTTP· ${preview}`);

        off = bodyEnd;
        blocks++;
    }

    if (off < buf.length)
        lines.push(`# HTTP: ${buf.length - off} byte sisa tidak terparse di offset ${off}`);
    return lines;
}
