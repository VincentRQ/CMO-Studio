-- Editor console example. Reads the open scenario without advancing the clock.
local s = VP_GetScenario()
print("Database " .. tostring(s.DBUsed))
print("State " .. tostring(s.Status))
print("Sides " .. tostring(s.Sides))
print("Time " .. tostring(ScenEdit_CurrentTime()))
