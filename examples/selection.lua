-- Inspect your selection in the editor.
local pick = ScenEdit_SelectedUnits()
local count = 0
for _, item in pairs((pick and pick.units) or {}) do
    local u = ScenEdit_GetUnit({guid=item.guid})
    if u and u.side == ScenEdit_PlayerSide() then
        print(u.name .. " / " .. tostring(u.unitstate))
        count = count + 1
    end
end
return count
