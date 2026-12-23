from __future__ import annotations
import json, webbrowser
from core.outcome import done, failed, untrusted, unverified
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root
from features import _spatial_engineer_core as eng
from features import _spatial_engineer_server as server

FEATURE_SETTINGS=WORKSPACE_SETTINGS
TOOL={
'name':'spatial_engineer','tier':'core','brief':'Create and edit hardware-oriented 3D projects with a live spatial workspace.',
'description':('Command-driven spatial engineering workspace. Projects live in the configured Workspace folder. '
'Create projects and box/cylinder parts, modify precise dimensions/transforms, measure, select, delete, undo/redo, save versions, open a live local 3D workbench, export scene JSON, and optionally export an FCStd file through FreeCADCmd when installed. '
'The workbench polls the same project state, so Mark edits become visible while the user is viewing the project. Geometric operations are not structural/thermal validation and must not be described as such.'),
'parameters':{'type':'OBJECT','properties':{
'action':{'type':'STRING','enum':['doctor','list_projects','new_project','status','add_part','modify_part','modify_selected','delete_part','delete_selected','select_part','measure','measure_selected','undo','redo','save_version','open_workbench','stop_workbench','export_scene','export_freecad']},
'project':{'type':'STRING','description':'Project slug returned by new_project or list_projects.'},
'name':{'type':'STRING'},'kind':{'type':'STRING','enum':['box','cylinder']},
'dimensions_json':{'type':'STRING','description':'JSON dimensions. box: length,width,height. cylinder: radius,height. Model units are millimetres by convention.'},
'transform_json':{'type':'STRING','description':'Optional JSON transform x,y,z,rx,ry,rz; positions millimetres, rotations degrees.'},
'part_id':{'type':'STRING'},'patch_json':{'type':'STRING','description':'modify_part JSON patch with name, dimensions, transform, material or notes.'},
'material':{'type':'STRING'},'notes':{'type':'STRING'},'label':{'type':'STRING'}},'required':['action']}}

def _json(text, default=None):
    if text in (None,''): return default
    if not isinstance(text,str) or len(text.encode('utf-8'))>8192: raise eng.EngineerError('JSON argument is missing or oversized.')
    try: v=json.loads(text)
    except Exception: raise eng.EngineerError('Provide valid JSON.') from None
    if not isinstance(v,dict): raise eng.EngineerError('JSON argument must be an object.')
    return v

def _wrap(action,payload,verified=True):
    head=done('spatial_engineer',operation=action) if verified else unverified('spatial_engineer','The local browser handoff was requested but not independently verified.',operation=action)
    return head+'\n'+untrusted('spatial_engineer',json.dumps(payload,ensure_ascii=False,allow_nan=False))

def run(parameters,player=None,session_memory=None):
    try:
        if not isinstance(parameters,dict): raise eng.EngineerError('Provide the declared action arguments.')
        action=parameters.get('action'); workspace=get_workspace_root()
        if action=='doctor': return _wrap(action,{'workspace':str(workspace),'freecad_cmd':eng.find_freecad(),'project_count':len(eng.list_projects(workspace))})
        if action=='list_projects': return _wrap(action,{'projects':eng.list_projects(workspace)})
        if action=='new_project': return _wrap(action,{'project':eng.create_project(workspace,parameters.get('name',''))})
        project=parameters.get('project')
        if not isinstance(project,str): raise eng.EngineerError('This action requires project.')
        if action=='status': return _wrap(action,{'project':eng.load_project(workspace,project)})
        if action=='add_part':
            state,part=eng.add_part(workspace,project,parameters.get('kind'),parameters.get('name',''),_json(parameters.get('dimensions_json')), _json(parameters.get('transform_json'),{}),parameters.get('material',''),parameters.get('notes',''))
            return _wrap(action,{'part':part,'revision':state['revision']})
        if action in {'modify_part','modify_selected'}:
            part_id=parameters.get('part_id')
            if action=='modify_selected':
                current=eng.load_project(workspace,project); part_id=current.get('selection')
                if not part_id: raise eng.EngineerError('No part is selected in this project.')
            state,part=eng.modify_part(workspace,project,part_id,_json(parameters.get('patch_json'))); return _wrap(action,{'part':part,'revision':state['revision']})
        if action in {'delete_part','delete_selected'}:
            part_id=parameters.get('part_id')
            if action=='delete_selected':
                current=eng.load_project(workspace,project); part_id=current.get('selection')
                if not part_id: raise eng.EngineerError('No part is selected in this project.')
            state,part=eng.delete_part(workspace,project,part_id); return _wrap(action,{'deleted':part,'revision':state['revision']})
        if action=='select_part': return _wrap(action,{'project':eng.select_part(workspace,project,parameters.get('part_id'))})
        if action in {'measure','measure_selected'}:
            part_id=parameters.get('part_id')
            if action=='measure_selected':
                current=eng.load_project(workspace,project); part_id=current.get('selection')
                if not part_id: raise eng.EngineerError('No part is selected in this project.')
            return _wrap(action,eng.measure_part(workspace,project,part_id))
        if action=='undo': return _wrap(action,{'project':eng.undo(workspace,project)})
        if action=='redo': return _wrap(action,{'project':eng.redo(workspace,project)})
        if action=='save_version':
            p=eng.save_version(workspace,project,parameters.get('label','manual')); return _wrap(action,{'saved':str(p.relative_to(workspace))})
        if action=='export_scene':
            p=eng.export_scene_json(workspace,project); return _wrap(action,{'saved':str(p.relative_to(workspace))})
        if action=='export_freecad':
            p=eng.export_freecad(workspace,project); return _wrap(action,{'saved':str(p.relative_to(workspace))})
        if action=='open_workbench':
            s=server.start(workspace,project)
            try: requested=bool(webbrowser.open(s.url,new=2))
            except Exception: requested=False
            return _wrap(action,{'url':s.url,'browser_handoff_requested':requested,'project':project},False)
        if action=='stop_workbench': return _wrap(action,{'stopped':server.stop()})
        raise eng.EngineerError('Unknown spatial_engineer action.')
    except eng.EngineerError as exc: return failed('spatial_engineer',str(exc))
    except (OSError,ValueError,TypeError,RuntimeError): return failed('spatial_engineer','The spatial engineering operation failed; no result was verified.')


TOOL["handler"] = run
