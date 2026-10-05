import importlib
m = importlib.import_module('backend.runtime_layer.api_server')
print('_attempt_model_unload' in m.__dict__)
print(m._attempt_model_unload)
