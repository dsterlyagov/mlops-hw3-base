from empath.jaeger import summarize


def test_summary_parent_and_redaction():
    root = {'traceId':'t','spanId':'a','name':'POST /chat','startTimeUnixNano':'1000000','endTimeUnixNano':'3000000'}
    child = {**root, 'spanId':'b', 'name':'llm.call', 'parentSpanId':'a', 'attributes':[
        {'key':'llm.input_tokens','value':{'intValue':'3'}},
        {'key':'private','value':{'stringValue':'secret'}}]}
    orphan = {**child, 'spanId':'c','parentSpanId':'missing'}
    result = summarize({'resourceSpans':[{'scopeSpans':[{'spans':[root, child, orphan, child]}]}]})
    assert result['trace_count'] == 1 and result['span_count'] == 3
    assert result['missing_parent_count'] == 1
    assert result['spans'][0]['duration_ms'] == 2
    assert 'secret' not in str(result)
