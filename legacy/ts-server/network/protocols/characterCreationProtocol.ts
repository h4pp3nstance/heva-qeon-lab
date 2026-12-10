import Character from "../../core/character";
import { playTutorialEntry } from "../../game/worldBurst";
import HevaClient from "../hevaClient";
import HevaProtocolWriter from "../hevaProtocolWriter";

export default class CharacterCreationProtocol
{
    static sendNameTooLong(client: HevaClient)
    {
        let writer = new HevaProtocolWriter(0x13);

        writer.writeByte(0x06);

        client.sendPacket(writer);
    }

    static sendNameUnavailable(client: HevaClient)
    {
        let writer = new HevaProtocolWriter(0x13);

        writer.writeByte(0x03);

        client.sendPacket(writer);
    }

    static sendNameDuplicated(client: HevaClient)
    {
        let writer = new HevaProtocolWriter(0x13);

        writer.writeByte(0x02);

        client.sendPacket(writer);
    }

    static sendCharactersFull(client: HevaClient)
    {
        let writer = new HevaProtocolWriter(0x13);

        writer.writeByte(0x04);

        client.sendPacket(writer);
    }

    static sendNameAvailable(client: HevaClient)
    {
        let writer = new HevaProtocolWriter(0x11);

        writer.writeByte(0x00);

        client.sendPacket(writer);
    }

    static sendCreateCharacter(client: HevaClient, character: Character)
    {
        let writer = new HevaProtocolWriter(0x13);

        writer.writeByte(0x00);

        character.writeCharacterLightData(writer);

        client.sendPacket(writer);

        //setTimeout(() => CharacterCreationProtocol.teste(client, 0, 0), 1000);
    }

    static sendCharacterList(client: HevaClient, characters: Character[] = [])
    {
        let writer = new HevaProtocolWriter(0x12);

        writer.writeUInt32(0);
        writer.writeUInt32(0);

        writer.writeByte(characters.length);

        for (let c of characters)
            c.writeCharacterLightData(writer);

        client.sendPacket(writer);
    }

    static sendConnectToGameServer(client: HevaClient, ip: string = "127.0.0.1", port: number = 50000)
    {
        let writer = new HevaProtocolWriter(15);

        const ipParts = ip.split('.').map(part => parseInt(part));
        const ipBinary = ((ipParts[0] << 24) | (ipParts[1] << 16) | (ipParts[2] << 8) | ipParts[3]) >>> 0;

        writer.writeUInt16(port);
        writer.writeUInt32(ipBinary);
        writer.writeUInt32(0xabcdef12); // this seems to be a new encryption key, need to check

        client.sendPacket(writer);
    }

    static sendPlay(client: HevaClient, name: string = "teste")
    {
        playTutorialEntry(client, name);
    }
}
