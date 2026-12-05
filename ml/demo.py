import json
from dataclasses import asdict
from ml.predict import EXAMPLES,score
if __name__=='__main__':
    for i,a in enumerate(EXAMPLES,1):
        print(f'Синтетическая заявка {i}')
        print(json.dumps(asdict(score(a)),ensure_ascii=False,indent=2))
