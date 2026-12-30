// Adapted from Itasca727/DS-WHITE dd54d65 (MIT). Stage in generated base/tests
// after the overlays. Test the pinned writer, not the Pro implementation.
import assert from 'node:assert/strict'
import test from 'node:test'
import { zipSync } from 'fflate'
import { EXPORT_FORMAT_VERSION } from '../src/services/chat/history/format.ts'
import { INDEX_PATH, MANIFEST_PATH, imagePath, sessionPath } from '../src/services/chat/history/paths.ts'
import { writeArchive } from '../src/services/chat/history/zipWriter.ts'
import { isZipFile, readArchive, readEntry } from '../src/services/chat/history/zipReader.ts'
import { sniffSupportedImage } from '../src/services/imageFormat.ts'

const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64')
const date = '2026-12-29T00:00:00Z'
const info = { id: 'local', title: '旅行记录', pinned: false, inserted_at: date, updated_at: date }
const photo = {
  id: 'image1', file_name: '照片 附件.png', file_size: png.length, token_usage: null,
  inserted_at: date, is_image: true, width: 1, height: 1,
  export_path: imagePath(info.id, 'image1', '照片 附件.png')
}
const message = {
  id: 1, parent_id: null, role: 'USER', status: 'FINISHED', inserted_at: date,
  thinking_enabled: false, search_enabled: false, accumulated_token_usage: 0,
  fragments: [{ type: 'FILE', files: [photo] }, { type: 'REQUEST', content: '这张照片拍于杭州。' }]
}
const json = value => Buffer.from(JSON.stringify(value))
const entries = {
  [MANIFEST_PATH]: json({ export_format_version: EXPORT_FORMAT_VERSION }),
  [sessionPath(info.id)]: json({ ...info, current_message_id: 1, messages: [message] }),
  [INDEX_PATH]: json([{ ...info, message_count: 1 }]),
  [photo.export_path]: png
}

for (const mode of ['export', 'deflate']) {
  test('history ZIP with Chinese attachment name and PNG bytes: ' + mode, async () => {
    const data = mode === 'export'
      ? await writeArchive(Object.entries(entries).map(([name, bytes]) => ({ name, blob: new Blob([bytes]) })))
      : zipSync(entries, { level: 6 })
    const file = new File([data], '聊天记录.zip')
    assert.equal(await isZipFile(file), true)
    const files = new Map()
    for await (const entry of readArchive(file)) {
      assert.ok(!files.has(entry.path))
      const blob = await readEntry(entry)
      assert.deepEqual(Buffer.from(await blob.arrayBuffer()), entries[entry.path])
      files.set(entry.path, blob)
    }
    assert.deepEqual([...files.keys()], Object.keys(entries))
    const session = JSON.parse(await files.get(sessionPath(info.id)).text())
    const [attachment] = session.messages[0].fragments[0].files
    assert.equal(attachment.export_path, 'chat_sessions/local_files/image1_照片 附件.png')
    assert.equal(await sniffSupportedImage(files.get(attachment.export_path)), 'image/png')
  })
}
