"""Numbers of the stock car being replaced. Without DONOR they are the '72 Tulip's, which the scripts were written for;
DONOR=<folder> (such as donors/intruder) reads donor.json and budget_*.json from there."""
import json,os
HERE=os.path.dirname(os.path.abspath(__file__)); DIR=os.environ.get('DONOR'); J={}
if DIR:
    if not os.path.isdir(DIR): DIR=os.path.join(HERE,DIR)
    J=json.load(open(os.path.join(DIR,'donor.json')))
def path(name):
    """a data file, the donor's own if it has one"""
    p=os.path.join(DIR or HERE,name); return p if os.path.exists(p) else os.path.join(HERE,name)
def pairs(d): return {k:tuple(v) for k,v in d.items()}
def car(name=None):
    """the script that says what is what on the source car: cars/<CAR>.py, the M340i's without CAR; or another file from there"""
    return os.path.join(HERE,'cars',name or os.environ.get('CAR','m340i')+'.py')
