import Character from "../core/character";
import HevaServer from "../main/hevaServer";
import TCPClient from "./core/tcp/tcpClient";
import HevaProtocolReader from "./hevaProtocolReader";
import HevaProtocolWriter from "./hevaProtocolWriter";
import { deobfuscateClientPacket, deobfuscateClientPacketHeader, obfuscateServerPacket, readTable2 } from "./packetUtils";
import ProtocolHandler from "./protocolHandler";

export default class HevaClient
{
    #id: number;
    #server: HevaServer;
    #client: TCPClient;

    #packetsReceived: number;

    #pending: Buffer;
    // Index of the packet at the head of #pending once it has been decoded
    // and dispatched but its exact wire length is not pinned yet (-1 = none).
    #dispatchedIdx: number;

    #charLimit: number;
    #characters: Character[];

    constructor(server: HevaServer, client: TCPClient, id: number)
    {
        this.#server = server;
        this.#client = client;
        this.#id = id;

        this.#packetsReceived = 0;
        this.#pending = Buffer.alloc(0);
        this.#dispatchedIdx = -1;
    
        this.#charLimit = 2;
        this.#characters = [];
    }

    async handleData(data: Buffer)
    {
        // Distilled from live capture: one TCP segment can hold a partial
        // packet, a whole packet, or several packets, and the wire length
        // varies per packet (+0/+3/+5 observed) — never assume 1 segment =
        // 1 packet. Buffer everything and frame via header validation.
        // The client's packet index is usually +1 but jumps (observed +2
        // after a server batch), so scan a small index window.
        this.#pending = Buffer.concat([this.#pending, data]);

        // Decode head packet (dispatch replies immediately — the client
        // waits for our answer before sending more), then pin its exact
        // wire length via the next packet's header before consuming.
        while (this.#pending.length >= 6)
        {
            if (this.#dispatchedIdx < 0)
            {
                let done = false;
                for (let ni = this.#packetsReceived; ni < this.#packetsReceived + 8 && !done; ni++)
                {
                    const probe = Buffer.from(this.#pending.subarray(0, 5));
                    if (!deobfuscateClientPacketHeader(probe, ni))
                        continue;
                    const masked = probe.readUInt32LE(1);
                    const logical = (probe.readUInt16LE(0) & 0xFFF) - (masked >>> 29);
                    if (logical < 6 || logical > 4095)
                        continue;
                    const slice = Buffer.from(this.#pending.subarray(0, Math.min(this.#pending.length, logical + 16)));
                    if (slice.length < 6)
                        continue;
                    try { deobfuscateClientPacketHeader(slice, ni); } catch { continue; }
                    const dec = deobfuscateClientPacket(slice);
                    if (!dec || dec.readUInt16LE(0) !== logical)
                        continue;
                    this.#dispatchedIdx = ni;
                    console.log("deobfuscated:", dec);
                    ProtocolHandler.handleData(this, new HevaProtocolReader(dec));
                    done = true;
                }

                if (!done)
                {
                    console.error(`Invalid packet stream (id ${this.#id}, packetsReceived ${this.#packetsReceived}, buffered ${this.#pending.length})`);
                    return;
                }
            }

            // Consume the dispatched packet: smallest offset where a later
            // index validates with a body confirm (needs its bytes present).
            let consumed = false;
            const maxW = Math.min(4100, this.#pending.length);
            for (let w = 6; w <= maxW && !consumed; w++)
            {
                if (this.#pending.length < w + 5)
                    break;
                for (let ni = this.#dispatchedIdx + 1; ni < this.#dispatchedIdx + 9 && !consumed; ni++)
                {
                    const np = Buffer.from(this.#pending.subarray(w, w + 5));
                    let ok: unknown = null;
                    try { ok = deobfuscateClientPacketHeader(np, ni); } catch { continue; }
                    if (!ok)
                        continue;
                    const masked = np.readUInt32LE(1);
                    const logical = (np.readUInt16LE(0) & 0xFFF) - (masked >>> 29);
                    if (logical < 6 || logical > 4095)
                        continue;
                    if (this.#pending.length < w + 6)
                        continue;
                    const slice = Buffer.from(this.#pending.subarray(w, Math.min(this.#pending.length, w + logical + 16)));
                    try { deobfuscateClientPacketHeader(slice, ni); } catch { continue; }
                    const dec = deobfuscateClientPacket(slice);
                    if (!dec || dec.readUInt16LE(0) !== logical)
                        continue;
                    this.#pending = this.#pending.subarray(w);
                    this.#packetsReceived = ni;
                    this.#dispatchedIdx = -1;
                    consumed = true;
                }
            }

            if (!consumed)
                return; // wait for more data (next packet or stream end)
        }
    }

    resetPacketCount()
    {
        this.#packetsReceived = 0;
        this.#pending = Buffer.alloc(0);
        this.#dispatchedIdx = -1;
    }

    sendPacket(writer: HevaProtocolWriter)
    {
        console.log(writer.buffer.toString("hex"));
        let buffer = writer.getBuffer();

        console.log("sending:" + buffer.toString("hex"));

        this.#client.sendData(buffer);
    }

    disconnect(reason: string)
    {
        console.warn("Disconnecting client:", reason);
    }

    get remoteAddress(): string
    {
        return this.#client.remoteAddress;
    }

    canCreateMoreCharacters(): boolean
    {
        return this.#characters.length < this.#charLimit;
    }

    addCharacter(character: Character)
    {
        this.#characters.push(character);
    }

    lastCharacter(): Character | undefined
    {
        return this.#characters[this.#characters.length - 1];
    }
}