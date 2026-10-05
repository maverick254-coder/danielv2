import sys, os
sys.path.insert(0, os.path.abspath(os.getcwd()))
import backend.runtime_layer.api_server as s
print('module file:', s.__file__)
for r in sorted(s.app.url_map.iter_rules(), key=lambda x: x.rule):
    print(r.rule)
