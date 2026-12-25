import unittest
from scripts.update import Document,extract,merge,official
STAMP="2026-12-25T00:00:00+00:00"
class ScannerTests(unittest.TestCase):
    def test_sg(self):
        m={"id":"sg","url":"https://naturmuseumsg.ch/"}
        url=m["url"]+"aktuell/sonderausstellungen/"
        html='<h1>Sonderausstellungen</h1><h2>«Der Fuchs – Meister der Anpassung»</h2><p>3. Oktober 2026 bis 28. Februar 2027</p><h2>Allerlei rund ums Ei</h2><p>16. März bis 2. Mai 2027</p>'
        out=extract(Document(html),m,url,STAMP)
        self.assertEqual([(o["start"],o["end"]) for o in out],[("2026-10-03","2027-02-28"),("2027-03-16","2027-05-02")])
    def test_tg(self):
        m={"id":"tg","url":"https://naturmuseum.tg.ch/"}
        out=extract(Document('<li>27. Dezember 2026, 10:30 Uhr</li><h2>Was heisst schon alt?</h2>'),m,m["url"]+"de/angebote/veranstaltungen.html/15551",STAMP)
        self.assertEqual(out[0]["start"],"2026-12-27")
    def test_jsonld(self):
        m={"id":"x","url":"https://www.example.org/"}
        o=extract(Document('<script type="application/ld+json">{"@graph":[{"@type":"ExhibitionEvent","name":"Test","startDate":"2027-01-02","endDate":"2027-02-02","url":"/test"}]}</script>'),m,m["url"],STAMP)[0]
        self.assertEqual(o["end"],"2027-02-02")
        old={}; changes=[];merge(old,o,changes,STAMP);merge(old,o.copy(),changes,STAMP)
        self.assertEqual(len(old),1);self.assertEqual(len(changes),1)
        merge(old,dict(o,end="2027-02-03"),changes,STAMP);self.assertEqual(changes[-1]["type"],"changed")
    def test_botanical_year_crossing(self):
        url="https://www.bg.uzh.ch/de/aktuell/Ausstellungen.html"
        m={"id":"bg-zh","url":url}
        html='<h2>Fokusausstellung Durian und Rambutan</h2><p>Fokusausstellung vom 8. Dezember bis 28. Februar 2027</p>'
        out=extract(Document(html),m,url,STAMP)
        self.assertEqual((out[0]["start"],out[0]["end"]),("2026-12-08","2027-02-28"))
    def test_hunting_exhibition(self):
        url="https://www.museum-urnaesch.ch/aktuelles/sonderausstellung/wild"
        m={"id":"urnaesch","url":url}
        out=extract(Document("<h2>Wild. Wald. Wir. – Wildtiere und Jagd erleben</h2><p>21.03.2026–07.02.2027</p>"),m,url,STAMP)
        self.assertEqual((out[0]["start"],out[0]["end"]),("2026-03-21","2027-02-07"))
    def test_domain(self):
        self.assertTrue(official("https://example.org/test","https://www.example.org/"))
        self.assertFalse(official("https://example.org.evil.invalid/","https://example.org/"))
if __name__=="__main__":unittest.main()
