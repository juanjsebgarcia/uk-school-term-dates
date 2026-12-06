from hypothesis import settings

# No example database: keeps the working tree free of a .hypothesis/ folder.
settings.register_profile("project", database=None, deadline=None)
settings.load_profile("project")
