"""医疗信息综合搜索测试（医生 / 科室 / 疾病 / 症状）。"""

import re

from conftest import login


def _search(client, q):
    return client.get('/search', query_string={'q': q})


def test_search_page_without_query(client):
    resp = client.get('/search')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '热门搜索' in text


def test_search_doctor_by_name(client):
    resp = _search(client, '张伟')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '医生（1）' in text
    assert 'href="/doctors/1"' in text


def test_search_doctor_by_specialty(client):
    resp = _search(client, '胃食管反流')
    text = resp.get_data(as_text=True)
    assert '医生' in text
    assert '孙立群' in text


def test_search_department(client):
    resp = _search(client, '消化内科')
    text = resp.get_data(as_text=True)
    assert '科室（1）' in text
    assert 'href="/departments/6"' in text


def test_search_disease(client):
    resp = _search(client, '胃炎')
    text = resp.get_data(as_text=True)
    assert '疾病（1）' in text
    assert '推荐科室：消化内科' in text


def test_search_symptom(client):
    resp = _search(client, '头痛')
    text = resp.get_data(as_text=True)
    assert '症状（2）' in text
    assert '相关疾病：偏头痛、高血压、颈椎病、鼻窦炎' in text


def test_search_multiple_groups(client):
    resp = _search(client, '内科')
    text = resp.get_data(as_text=True)
    assert '科室（' in text
    assert '消化内科' in text and '心血管内科' in text


def test_search_no_result(client):
    resp = _search(client, '不存在的关键词xyz')
    assert resp.status_code == 200
    assert '未找到' in resp.get_data(as_text=True)


def test_search_special_characters_safe(client):
    for q in ['%"', "' OR 1=1 --", '<script>alert(1)</script>', '%_\\']:
        resp = _search(client, q)
        assert resp.status_code == 200


def test_search_doctor_links_to_schedule_page(client):
    resp = _search(client, '张伟')
    text = resp.get_data(as_text=True)
    assert '查看排班' in text
    assert 'href="/doctors/1"' in text


def test_header_search_form_on_pages(client):
    resp = client.get('/')
    text = resp.get_data(as_text=True)
    assert 'header-search' in text
    assert '医生 / 科室 / 疾病 / 症状' in text

    resp = client.get('/departments')
    assert 'header-search' in resp.get_data(as_text=True)
