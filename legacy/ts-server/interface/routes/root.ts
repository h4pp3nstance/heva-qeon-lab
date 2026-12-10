import * as express from "express";
import path from "path";

export = (() => {
    let router = express.Router();

    router.get('/', (req, res) => {
        res.status(200).json({ message: `Hello World with Typescript` })
    });

    router.get('/favicon.ico', (req, res) => {
        res.status(204).send("");
    });

    // Client script build pembanding lama dari upstream, dipertahankan
    // sebagai referensi legacy. Lab Qeon aktif tidak memakai route ini.
    router.get('/client.as', (req, res) => {
        res.status(200).sendFile(path.join(__dirname, "../../res/angelScript/client.as"));
    });

    // QEON Version
    router.get('/HevaID.as', (req, res) => {
        res.status(200).sendFile(path.join(__dirname, "../../res/angelScript/HevaID.as"));
    });

    return router;
})();
