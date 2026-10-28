// Change only the scene-settings ZIP member; animation/tool members retain their bytes.
import fs from "node:fs";
import zlib from "node:zlib";
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

export function archive(bytes) {
  const end = bytes.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  assert(
    end >= 0 &&
      bytes.readUInt16LE(end + 4) === 0 &&
      bytes.readUInt16LE(end + 6) === 0,
    "Unsupported native ZIP",
  );
  const count = bytes.readUInt16LE(end + 10),
    central = bytes.readUInt32LE(end + 16),
    entries = [];
  assert(
    count < 65535 && central < 0xffffffff,
    "ZIP64 native files require a different writer",
  );
  let offset = central;
  for (let i = 0; i < count; i++) {
    assert.equal(bytes.readUInt32LE(offset), 0x02014b50);
    const length =
      46 +
      bytes.readUInt16LE(offset + 28) +
      bytes.readUInt16LE(offset + 30) +
      bytes.readUInt16LE(offset + 32);
    entries.push({
      name: bytes.toString(
        "utf8",
        offset + 46,
        offset + 46 + bytes.readUInt16LE(offset + 28),
      ),
      header: Buffer.from(bytes.subarray(offset, offset + length)),
      local: bytes.readUInt32LE(offset + 42),
    });
    offset += length;
  }
  assert.equal(offset, end);
  return { bytes, end, central, entries };
}

export function member(zip, name) {
  const entry = zip.entries.find((e) => e.name === name);
  assert(entry, "Missing native member " + name);
  const { bytes } = zip,
    local = entry.local,
    header = entry.header;
  assert.equal(bytes.readUInt32LE(local), 0x04034b50);
  assert.equal(header.readUInt16LE(8) & 1, 0, "Encrypted native ZIP");
  const start =
    local +
    30 +
    bytes.readUInt16LE(local + 26) +
    bytes.readUInt16LE(local + 28);
  const value = bytes.subarray(start, start + header.readUInt32LE(20)),
    method = header.readUInt16LE(10);
  const decoded =
    method === 93
      ? zlib.zstdDecompressSync(value)
      : method === 8
        ? zlib.inflateRawSync(value)
        : method === 0
          ? value
          : null;
  assert(decoded, "Unsupported native compression");
  assert.equal(decoded.length, header.readUInt32LE(24));
  assert.equal(zlib.crc32(decoded), header.readUInt32LE(16));
  return decoded;
}

export function replaceMember(zip, name, value) {
  const entries = [...zip.entries].sort((a, b) => a.local - b.local),
    chunks = [],
    headers = [];
  let offset = 0;
  for (let i = 0; i < entries.length; i++) {
    const entry = entries[i],
      header = Buffer.from(entry.header);
    header.writeUInt32LE(offset, 42);
    if (entry.name === name) {
      const method = header.readUInt16LE(10),
        flags = header.readUInt16LE(8) & ~8;
      const compressed =
          method === 93
            ? zlib.zstdCompressSync(value)
            : zlib.deflateRawSync(value),
        crc = zlib.crc32(value),
        filename = Buffer.from(name);
      const local = Buffer.alloc(30);
      local.writeUInt32LE(0x04034b50, 0);
      local.writeUInt16LE(header.readUInt16LE(6), 4);
      local.writeUInt16LE(flags, 6);
      local.writeUInt16LE(method, 8);
      local.writeUInt16LE(header.readUInt16LE(12), 10);
      local.writeUInt16LE(header.readUInt16LE(14), 12);
      local.writeUInt32LE(crc, 14);
      local.writeUInt32LE(compressed.length, 18);
      local.writeUInt32LE(value.length, 22);
      local.writeUInt16LE(filename.length, 26);
      header.writeUInt16LE(flags, 8);
      header.writeUInt32LE(crc, 16);
      header.writeUInt32LE(compressed.length, 20);
      header.writeUInt32LE(value.length, 24);
      chunks.push(local, filename, compressed);
      offset += local.length + filename.length + compressed.length;
    } else {
      const chunk = zip.bytes.subarray(
        entry.local,
        entries[i + 1]?.local ?? zip.central,
      );
      chunks.push(chunk);
      offset += chunk.length;
    }
    headers.push(header);
  }
  const ending = Buffer.from(zip.bytes.subarray(zip.end));
  ending.writeUInt32LE(
    headers.reduce((n, h) => n + h.length, 0),
    12,
  );
  ending.writeUInt32LE(offset, 16);
  return Buffer.concat([...chunks, ...headers, ending]);
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  const [source, output, fps] = process.argv.slice(2),
    zip = archive(fs.readFileSync(source));
  const original = member(zip, "scene/scene_settings.json").toString("utf8");
  const settings = JSON.parse(original);
  if (!output) console.log(JSON.stringify(settings, null, 2));
  else {
    assert(
      Number.isFinite(Number(fps)) && Number(fps) > 0 && Number(fps) <= 240,
      "Invalid native FPS",
    );
    assert.equal(settings.Header.Type, "SceneSettings");
    assert(Number.isFinite(settings.Data.FPS), "Missing native FPS");
    const previous = settings.Data.FPS;
    // Cascadeur distinguishes JSON integers from doubles (boost::variant).
    // Re-serializing the document turns unrelated 980.0/1.0 fields into ints
    // and makes native loading fail. Preserve every other byte and numeric type.
    const pattern = /("FPS"\s*:\s*)[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?/g;
    assert.equal(
      [...original.matchAll(pattern)].length,
      1,
      "Ambiguous native FPS field",
    );
    const literal = Number.isInteger(Number(fps))
      ? Number(fps).toFixed(1)
      : String(Number(fps));
    const updated = original.replace(
      pattern,
      (_all, prefix) => prefix + literal,
    );
    const patched = replaceMember(
      zip,
      "scene/scene_settings.json",
      Buffer.from(updated),
    );
    const checked = archive(patched);
    assert.deepEqual(
      member(checked, "scene/scene.json"),
      member(zip, "scene/scene.json"),
      "Animation changed during FPS update",
    );
    fs.writeFileSync(output, patched, { flag: "wx" });
    console.log(
      JSON.stringify({
        fps: Number(fps),
        previousFps: previous,
        animationPreserved: true,
      }),
    );
  }
}
