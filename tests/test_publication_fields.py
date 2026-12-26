import unittest

from arcp.publication_fields import parse_publication, publication_key
from arcp.publications import PUBLICATIONS, RESEARCH_TOPICS


class PublicationFieldsTest(unittest.TestCase):
    def setUp(self):
        self.form = dict(
            title=' A Paper ', venue=' SAT ', year='2026', topic=RESEARCH_TOPICS[0],
            authors='First Author, Feifei Ma', url='10.1145/3832221',
        )

    def test_clean_fields_without_copying_extra_form_values(self):
        result = parse_publication(dict(self.form, approved=True), 2026)
        self.assertEqual(result, dict(
            title='A Paper', venue='SAT', year=2026, topic=RESEARCH_TOPICS[0],
            authors=['First Author', 'Feifei Ma'], url='https://doi.org/10.1145/3832221',
            code='',
        ))

    def test_author_order_and_separators(self):
        raw = 'Alpha A，Beta B、C;D；马菲菲\r\nE F,\n'
        result = parse_publication(dict(self.form, authors=raw), 2026)
        self.assertEqual(result['authors'], ['Alpha A', 'Beta B', 'C', 'D', '马菲菲', 'E F'])

    def test_requires_full_author_name(self):
        for names in ('Feifei Mao', '马菲菲甲', 'X Feifei Ma', 'Bob;张健', '、；'):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, '作者'):
                parse_publication(dict(self.form, authors=names), 2026)

    def test_required_fields_and_limits(self):
        for key in self.form:
            with self.subTest(key=key), self.assertRaises(ValueError):
                parse_publication({k: v for k, v in self.form.items() if k != key}, 2026)
        for values in (
            dict(topic='其他'), dict(venue='期' * 101), dict(title='A' * 501),
            dict(authors='Feifei Ma,' + 'A' * 101), dict(authors='Feifei Ma' + ',B' * 1000),
            dict(url='https://example.com/' + 'x' * 2048), dict(code=None),
            dict(year=2027), dict(year=1899), dict(year='202.5'), dict(year='2_026'),
        ):
            with self.subTest(key=next(iter(values))), self.assertRaises(ValueError):
                parse_publication(dict(self.form, **values), 2026)

    def test_both_links_require_public_https_domains(self):
        for value in (
            'http://example.com/', '//example.com/', 'javascript:alert(1)', 'https:///bad',
            'https://localhost/', 'https://abc.localhost/', 'https://host.local/a',
            'https://intranet/', 'https://internal.lan/', 'https://127.0.0.1/',
            'https://[::1]/', 'https://[broken', 'https://10.0.0.1/', 'https://127.1/',
            'https://example.com:8001/', 'https://example.com:/', 'https://@example.com',
            'https://name:pw@example.com/', 'https://bad\\@example.com/',
            'https://a..org/', 'https://-host.org/', 'https://x.org/a b',
            'https://x.org/a%0A', 'https://x.org/%5c', 'https://x.org/\x00',
            'https://x.org/a\tb', 'https://x.org/\n', 'https://x.org/\u202e',
            'https://x.org/%E2%80%AE',
        ):
            for key in ('url', 'code'):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    parse_publication(dict(self.form, **{key: value}), 2026)

    def test_normalize_https_links_and_keep_non_doi_query(self):
        form = dict(self.form, url=' HTTPS://OpenReview.net:443/forum?id=abc ',
                    code='https://GitHub.com/Group/Repo')
        result = parse_publication(form, 2026)
        self.assertEqual(result['url'], 'https://openreview.net/forum?id=abc')
        self.assertEqual(result['code'], 'https://github.com/Group/Repo')
        key = publication_key(result['url'])
        self.assertEqual(key, publication_key('https://OPENREVIEW.net/forum/?id=abc#page'))
        self.assertNotEqual(key, publication_key('https://openreview.net/forum?id=ABC'))

    def test_doi_variants_and_acl_records(self):
        doi = '10.1109/ASE56229.2023.00013'
        for raw in (doi, 'https://doi.org/' + doi.lower(),
                    'https://dx.doi.org/' + doi + '/?utm_source=test#page'):
            with self.subTest(raw=raw):
                result = parse_publication(dict(self.form, url=raw), 2026)
                self.assertTrue(result['url'].startswith('https://doi.org/'))
                self.assertEqual(publication_key(raw), publication_key(doi))
        for number in ('1385', '1528'):
            paper_id = '2026.emnlp-main.' + number
            acl_url = 'https://aclanthology.org/' + paper_id
            key = publication_key('https://doi.org/10.18653/' + paper_id)
            self.assertEqual(key, publication_key(acl_url + '/'))
            self.assertEqual(key, publication_key(acl_url + '.pdf'))
        self.assertEqual(publication_key('https://aclanthology.org/2025.emnlp-main.809/'),
                         publication_key('10.18653/v1/2025.emnlp-main.809'))

    def test_reject_malformed_dois(self):
        for value in ('10.10/article', '10.1234/', 'https://doi.org/not-a-doi', '10.1234/../abc',
                      'https://dx.doi.org/10.1234/', 'https://doi.org/'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_publication(dict(self.form, url=value), 2026)

    def test_existing_publications_round_trip(self):
        for paper in PUBLICATIONS:
            with self.subTest(url=paper['url']):
                form = dict(paper, authors='、'.join(paper['authors']))
                result = parse_publication(form, paper['year'])
                self.assertEqual(result, {k: paper[k] for k in result})
