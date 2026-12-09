import ItemsController from "../controllers/itemsController";
import NetworkController from "../controllers/networkController";
import GameBoard from "../controllers/obfuscation/GameBoard";
import * as env from "../env";
import AuthServer from "./authServer";
import { readTable2 } from "../network/packetUtils";
import WinDivertProxy from "../network/windivertProxy";
import httpServer from "./httpServer";

export default class HevaServer
{
    static #instance: HevaServer;

    #devHtpp: httpServer;

    #auth: AuthServer;

    #itemsController: ItemsController;
    #networkController: NetworkController;

    #lookupTables: number[][];
    #validationTable: Buffer;
    #crcTable: number[];

    #windivert?: WinDivertProxy;

    static get lookupTables() { return HevaServer.#instance.#lookupTables; }
    static get validationTable() { return HevaServer.#instance.#validationTable; }    
    static get crcTable() { return HevaServer.#instance.#crcTable; }

    constructor()
    {
        HevaServer.#instance = this;

        this.#devHtpp = new httpServer();
        this.#auth = new AuthServer(env.PORT, env.LOGIN_PORT);

        let gameBoard = new GameBoard();
        gameBoard.initializeGameBoard(0xabcdef12); // default seed for the initial connection

        this.#lookupTables = gameBoard.getRows();
        this.#validationTable = Buffer.from(gameBoard.getFinalArray());
        this.#crcTable = [];
        
        this.#itemsController = new ItemsController();
        this.#networkController = new NetworkController(this);

        // Optional WinDivert proxy for packet redirection. Point it at the
        // addresses you control; no remote host is configured by default.
        // this.#windivert = new WinDivertProxy("127.0.0.1", 50000, "127.0.0.1");
    }

    /**
     * Build the packet tables (GameBoard + CRC) without starting any listener.
     * Offline tools (e.g. tools/decode-pcap.ts) need the same tables the live
     * server uses; start() calls this too.
     */
    static async initTables()
    {
        if (!HevaServer.#instance)
            HevaServer.#instance = new HevaServer();

        HevaServer.#instance.#crcTable = await readTable2();
    }

    async start()
    {
        await HevaServer.initTables();

        this.#devHtpp.start();
        this.#auth.start();
        
        await this.#itemsController.start();
        this.#networkController.start();

        if(this.#windivert)
            await this.#windivert.start();
    }
}