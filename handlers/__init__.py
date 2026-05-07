import pkgutil
import importlib
from aiogram import Router

def get_handlers_router() -> Router:
    main_router = Router()
    
    for loader, module_name, is_pkg in pkgutil.walk_packages(__path__):
        full_module_name = f"{__name__}.{module_name}"
        module = importlib.import_module(full_module_name)
        
        for item_name in dir(module):
            item = getattr(module, item_name)
            if isinstance(item, Router):
                main_router.include_router(item)
                
    return main_router