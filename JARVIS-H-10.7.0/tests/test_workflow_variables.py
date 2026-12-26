import pytest
from core.workflows.engine import WorkflowEngine, WorkflowError


def test_workflow_passes_prior_result_to_next_step(tmp_path):
    calls=[]
    def runner(skill,args):
        calls.append((skill,args))
        if skill=='calculator': return {'result': {'formatted':'42','value':42}}
        return {'result': {'received':args['text'], 'numeric':args['number']}}
    engine=WorkflowEngine(tmp_path/'workflows.db',runner,{'calculator','text_analyzer'})
    workflow=engine.create('variables','test',[
        {'skill_id':'calculator','arguments':{'expression':'6*7'}},
        {'skill_id':'text_analyzer','arguments':{'text':'resultado {{steps.0.result.formatted}}','number':'{{steps.0.result.value}}'}},
    ])
    result=engine.run(workflow['id'], {'name':'Daniel'})
    assert result['success'] is True
    assert calls[1][1] == {'text':'resultado 42','number':42}
    engine.close()


def test_workflow_can_use_input_and_reject_forward_references(tmp_path):
    engine=WorkflowEngine(tmp_path/'w.db',lambda skill,args:{'result':args},{'text_analyzer'})
    wf=engine.create('input','', [{'skill_id':'text_analyzer','arguments':{'text':'{{input.text}}'}}])
    assert engine.run(wf['id'], {'text':'hola'})['steps'][0]['result']['text']=='hola'
    with pytest.raises(WorkflowError):
        engine.create('forward','',[{'skill_id':'text_analyzer','arguments':{'text':'{{steps.1.result}}'}},
                                     {'skill_id':'text_analyzer','arguments':{'text':'x'}}])
    engine.close()


def test_workflow_rejects_private_and_unknown_variable_paths(tmp_path):
    engine=WorkflowEngine(tmp_path/'w.db',lambda skill,args:{'result':args},{'text_analyzer'})
    with pytest.raises(WorkflowError):
        engine.create('private','',[{'skill_id':'text_analyzer','arguments':{'text':'{{input.__class__}}'}}])
    valid=engine.create('missing-at-runtime','',[{'skill_id':'text_analyzer','arguments':{'text':'{{input.missing}}'}}])
    result=engine.run(valid['id'], {})
    assert result['success'] is False
    engine.close()
