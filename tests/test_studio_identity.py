"""Chapter identity regression tests against the Studio HTTP server."""
import json
import unittest

import test_studio_6 as helpers


class ChapterIdentityTests(unittest.TestCase):
    def setUp(self):
        t = helpers.Studio6Tests()
        t.setUp()
        self.addCleanup(t.tearDown)
        self.folder = t._seed_book('tabs', chapters=2, planned=2) / 'manuscript/chapters'
        self.url = t.base + '/api/books/tabs'
        self.a, self.b = self.detail()['chapters']
        self.old = self.snapshot()
        code, saved = self.edit(self.a, '# A carta\n\nTexto da primeira aba.')
        self.assertEqual(200, code)
        self.revision = saved['revision']['id']

    def detail(self):
        status, data = helpers._req(self.url)
        self.assertEqual(200, status)
        return data

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.folder.glob('chapter-*.md')}

    def post(self, path, **data):
        return helpers._req(self.url + path, method='POST', payload=data)

    def edit(self, chapter, text, force=False):
        # Also simulate old clients that sent an unguarded force request.
        return self.post('/chapters/' + chapter['file'], content=text, force=force,
                         expected_sha256=None if force else chapter['sha256'],
                         expected_chapter_id=None if force else chapter['chapter_id'])

    def swap(self):
        d = self.detail()
        ids = [c['chapter_id'] for c in d['chapters']]
        status, _ = self.post('/chapters/reorder', order=[self.b['file'], self.a['file']],
                              order_ids=ids[::-1], expected_chapter_ids=ids,
                              expected_list_version=d['chapters_list_version'])
        self.assertEqual(200, status)
        current = self.detail()
        self.assertEqual(ids[::-1], [c['chapter_id'] for c in current['chapters']])
        return current

    def test_force_after_conflict_then_reorder_must_not_change_another_chapter(self):
        text = '# A carta\n\nTexto da segunda aba.'
        status, conflict = self.edit(self.a, text)
        self.assertEqual(409, status)
        self.assertEqual(self.a['chapter_id'], conflict['current_chapter_id'])
        self.assertTrue(conflict['current_sha256'])  # UI now offers Overwrite Anyway.
        self.swap()
        before = self.snapshot()
        self.assertEqual(before[self.a['file']], self.old[self.b['file']])
        status, _ = self.post('/chapters/' + self.a['file'], content=text, force=True,
                              expected_chapter_id=conflict['current_chapter_id'],
                              expected_sha256=conflict['current_sha256'],
                              expected_list_version=conflict['current_list_version'])
        self.assertEqual((409, True), (status, before == self.snapshot()))
        status, _ = self.edit(self.a, text, force=True)
        self.assertEqual((409, True), (status, before == self.snapshot()),
                         'Overwrite confirmation must expire on reorder. '
                         f'HTTP {status}, other chapter overwritten: '
                         f'{self.snapshot()[self.a["file"]] == text.encode()}')

    def test_history_follows_chapter_after_reorder(self):
        current = self.swap()
        other, moved = current['chapters']
        def has_revision(ch):
            code, data = helpers._req(self.url + '/revisions?chapter=' + ch['file'])
            self.assertEqual(200, code)
            return self.revision in [r['id'] for r in data['revisions']]
        self.assertEqual((True, False), (has_revision(moved), has_revision(other)),
                         'History must follow the chapter ID instead of its old filename.')

    def check_structural_restore(self, current, moved, source):
        before = {c['chapter_id']: self.snapshot()[c['file']] for c in current['chapters']}
        status, payload = helpers._req(self.url + '/revisions?chapter=' + moved['file'])
        self.assertEqual(200, status)
        for row in payload['revisions']:
            if row['source'] != source or not row['can_restore_before']:
                continue  # A structural change need not expose a textual restore at all.
            code, _ = self.post('/restore', chapter=moved['file'], revision_id=row['id'],
                                which='before', expected_chapter_id=moved['chapter_id'],
                                expected_sha256=moved['sha256'],
                                expected_list_version=current['chapters_list_version'])
            self.assertIn(code, [200, 400, 409, 422])
            after = {c['chapter_id']: self.snapshot()[c['file']] for c in self.detail()['chapters']}
            self.assertTrue(all(after.get(cid) == data for cid, data in before.items()),
                            f'{source} restore HTTP {code}, wrong text for the surviving ID. '
                            f'Unique texts: {len(set(after.values()))} of {len(after)} chapters.')

    def test_restore_reorder_must_not_copy_previous_occupant(self):
        current = self.swap()
        self.check_structural_restore(current, current['chapters'][1], 'author_reorder')

    def test_restore_reindex_must_not_copy_deleted_text_over_survivor(self):
        d = self.detail()
        a = d['chapters'][0]
        code, _ = self.post('/chapters/' + a['file'] + '/delete',
                            expected_chapter_id=a['chapter_id'], expected_sha256=a['sha256'],
                            expected_list_version=d['chapters_list_version'])
        self.assertEqual(200, code)
        current = self.detail()
        remaining, = current['chapters']
        self.assertEqual(self.b['chapter_id'], remaining['chapter_id'])
        self.check_structural_restore(current, remaining, 'author_delete_reindex')

    def test_restore_before_at_new_position(self):
        current = self.swap()
        other, moved = current['chapters']
        status, result = self.post('/restore', chapter=moved['file'], revision_id=self.revision,
                                   which='before', expected_chapter_id=moved['chapter_id'],
                                   expected_sha256=moved['sha256'],
                                   expected_list_version=current['chapters_list_version'])
        self.assertEqual(200, status, result.get('error'))
        self.assertEqual(self.old[self.a['file']], self.snapshot()[moved['file']])
        self.assertEqual(self.old[self.b['file']], self.snapshot()[other['file']])

    def test_confirm_only_overwrites_the_exact_version_in_the_conflict(self):
        status, conflict = self.edit(self.a, 'Outdated edit')
        self.assertEqual(409, status)
        path = '/chapters/' + self.a['file']
        request = dict(force=True, content='Approved edit',
                       expected_chapter_id=conflict['current_chapter_id'],
                       expected_sha256=conflict['current_sha256'],
                       expected_list_version=conflict['current_list_version'])
        before = self.snapshot()
        for key in ('expected_sha256', 'expected_chapter_id', 'expected_list_version'):
            with self.subTest(missing=key):
                status, _ = self.post(path, **{k: v for k, v in request.items() if k != key})
                self.assertEqual(409, status)
                self.assertEqual(before, self.snapshot())
        self.assertEqual(200, self.post(path, **request)[0])
        request['content'] = 'Another new edit'
        self.assertEqual(409, self.post(path, **request)[0])
        self.assertEqual(b'Approved edit', self.snapshot()[self.a['file']])

    def test_confirm_expires_even_if_order_changes_back(self):
        _, conflict = self.edit(self.a, 'Another draft')
        self.swap()
        current = self.detail()
        ids = [c['chapter_id'] for c in current['chapters']]
        status, _ = self.post('/chapters/reorder', order_ids=ids[::-1],
                              order=[self.a['file'], self.b['file']], expected_chapter_ids=ids,
                              expected_list_version=current['chapters_list_version'])
        self.assertEqual(200, status)
        before = self.snapshot()
        code, _ = self.post('/chapters/' + self.a['file'], content='Old dialog', force=True,
                            expected_sha256=conflict['current_sha256'],
                            expected_chapter_id=conflict['current_chapter_id'],
                            expected_list_version=conflict['current_list_version'])
        self.assertEqual(409, code)
        self.assertEqual(before, self.snapshot())

    def test_structural_snapshots_blocked_even_with_direct_revision_id(self):
        current = self.swap()
        index = self.folder.parents[1] / '.book-genesis/studio-revisions.json'
        rows = json.loads(index.read_bytes())
        moved = current['chapters'][1]
        event = next(r for r in rows if r['source'] == 'author_reorder'
                     and r['chapter_id'] == moved['chapter_id'])
        before = self.snapshot()
        for which in ('before', 'after'):
            code, _ = self.post('/restore', chapter=moved['file'], revision_id=event['id'],
                                which=which, expected_chapter_id=moved['chapter_id'],
                                expected_sha256=moved['sha256'],
                                expected_list_version=current['chapters_list_version'])
            self.assertIn(code, (400, 409))
            self.assertEqual(before, self.snapshot())

    def test_legacy_revision_without_identity_cannot_overwrite_a_new_occupant(self):
        index = self.folder.parents[1] / '.book-genesis/studio-revisions.json'
        rows = json.loads(index.read_bytes())
        rows[0].pop('chapter_id')
        index.write_bytes(json.dumps(rows).encode())
        self.swap()
        before = self.snapshot()
        code, _ = self.post('/restore', chapter=self.a['file'], revision_id=self.revision,
                            which='before')
        self.assertIn(code, (400, 409))
        self.assertEqual(before, self.snapshot())


if __name__ == '__main__':
    unittest.main()
