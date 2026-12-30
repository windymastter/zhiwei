import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from workbench import app
import fact_sync
import factcheck

class NewsTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'live.json'
        for attr,value in (('LIVE',self.path),('HISTORY',Path(d.name)/'empty'),('COMPACT',True)):
            edit=patch.object(factcheck,attr,value)
            edit.start()
            self.addCleanup(edit.stop)
        factcheck.index.cache_clear()
        self.client=TestClient(app,base_url='http://127.0.0.1')
        self.addCleanup(self.client.close)
        self.url='https://www.piyao.org.cn/20261228/'+'a'*32+'/c.html'
        self.row=fact_sync.item(self.url,'网传“星河市明日将全面停课”不实')
        nop=patch.object(factcheck,'analyze_news',return_value=None)
        nop.start()
        self.addCleanup(nop.stop)

    def query(self,q):
        return self.client.post('/api/v1/news/check',json={'text':q})

    def write(self,rows):
        import json
        self.path.write_text(json.dumps({'rows':rows,'sources':{'daily':time.time()-60000}}))
        factcheck.index.cache_clear()

    def test_refute_and_no_label_transfer(self):
        self.write([self.row])
        result=self.query('星河市明日将全面停课。').json()
        self.assertEqual(result['status'],'refute')
        self.assertFalse(result['fresh'])
        for text in ['星河市明日不会全面停课','星河市后日将全面停课','星河市明日将全面停课？']:
            result=self.query(text).json()
            self.assertEqual(result['status'],'unknown')
            self.assertTrue(result['items'])
        with patch.object(factcheck,'analyze_news',return_value={'lead':self.row['claim']}):
            result=self.query('星河市明日将全面停课？请核实。').json()
            self.assertEqual(result['status'],'unknown')
            self.assertTrue(result['claim'].endswith('？'))
        self.assertEqual(self.query('完全无关的报纸文章').json()['items'],[])
        self.assertEqual(self.query('x').status_code,422)
        self.assertEqual(self.query('x'*3001).status_code,422)

    def test_conflicting_reports(self):
        self.write([self.row,dict(self.row,stance='support',url='https://example.com/posts/20')])
        self.assertEqual(self.query(self.row['claim']).json()['status'],'conflict')

    def test_sources_and_outages(self):
        for bad in ['http://127.0.0.1/','file:///x','javascript:alert(1)','https://x.com@localhost/']:
            self.assertFalse(factcheck.safe_url(bad))
            with self.assertRaises(ValueError):
                fact_sync.fetch(bad)
        self.write([self.row])
        with patch.object(fact_sync,'fetch',side_effect=TimeoutError):
            r=fact_sync.refresh(self.path)
        self.assertEqual(len(r['rows']),1)
        self.assertEqual(len(r['failed']),3)

    def test_parser(self):
        page='<p>辟 谣“星河市明日将全面停课”系谣言</p><p>详情：学校照常上课</p>'
        with patch.object(fact_sync,'fetch',return_value=page):
            self.assertEqual(fact_sync.details(self.url)[0]['snippet'],'学校照常上课')
        self.assertEqual(fact_sync.item(self.url,'是否会停课？最新消息公布')['stance'],'related')

if __name__=='__main__':unittest.main()
