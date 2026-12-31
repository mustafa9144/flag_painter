-- file: flag_painter.lua
-- Auto-paints the TARGET flag onto the middle grid.
-- Detects palette + flag image + grid dynamically (no hardcoded paths).

local Players = game:GetService("Players")
local UIS     = game:GetService("UserInputService")
local VIM     = game:GetService("VirtualInputManager")

local LP = Players.LocalPlayer
local PG = LP:WaitForChild("PlayerGui")

-- ================= CONFIG / STATE =================
local CONFIG = {
    FORCE_HORIZONTAL = false,
    AUTO_SUBMIT      = false,
    CLICK_DELAY      = 0.035,
    VERIFY           = true,
    RETRIES          = 2,
    COLOR_TOL        = 0.035,
}
local running  = false
local statusTx = "idle"
local infoTx   = ""
local progress = { done = 0, total = 0 }

-- ================= HELPERS =================
local function is_squareish(g, minS, maxS)
    if not g or not g:IsA("GuiObject") or not g.Visible then return false end
    local s = g.AbsoluteSize
    if s.X < (minS or 6) or s.Y < (minS or 6) then return false end
    if s.X > (maxS or 120) or s.Y > (maxS or 120) then return false end
    local mx = math.max(s.X, s.Y)
    return math.abs(s.X - s.Y) <= mx * 0.35
end

local function cdist(a, b)
    return (a.R - b.R)^2 + (a.G - b.G)^2 + (a.B - b.B)^2
end

local function same_color(a, b, tol)
    tol = tol or 0.02
    return a and b and cdist(a, b) <= tol
end

local function click_gui(obj)
    if not obj then return false end
    pcall(function() if firesignal then firesignal(obj.MouseButton1Click) end end)
    pcall(function() if obj.MouseButton1Click then obj.MouseButton1Click:Fire() end end)
    pcall(function() if obj.MouseButton1Down then obj.MouseButton1Down:Fire() end end)
    pcall(function() if obj.MouseButton1Up then obj.MouseButton1Up:Fire() end end)
    pcall(function() if firesignal and obj.Activated then firesignal(obj.Activated) end end)
    pcall(function() if obj.Activated then obj.Activated:Fire() end end)

    local cx = obj.AbsolutePosition.X + obj.AbsoluteSize.X * 0.5
    local cy = obj.AbsolutePosition.Y + obj.AbsoluteSize.Y * 0.5
    pcall(function()
        VIM:SendMouseButtonEvent(cx, cy, 0, true, game, 0)
        task.wait(0.01)
        VIM:SendMouseButtonEvent(cx, cy, 0, false, game, 0)
    end)
    return true
end

local function find_label(text)
    local up = text:upper()
    for _, d in ipairs(PG:GetDescendants()) do
        if d:IsA("TextLabel") and d.Visible then
            local t = (d.Text or ""):upper()
            if t:find(up, 1, true) then return d end
        end
    end
    return nil
end

-- ================= PALETTE =================
local function find_palette()
    local label = find_label("FLAG COLORS")
    local panel = label and label.Parent or nil
    local cands = {}

    if panel then
        for _, d in ipairs(panel:GetDescendants()) do
            if (d:IsA("Frame") or d:IsA("TextButton") or d:IsA("ImageButton")) and d.Visible then
                local s = d.AbsoluteSize
                if s.X >= 24 and s.Y >= 24 and s.X <= 160 and s.Y <= 160
                   and math.abs(s.X - s.Y) <= math.max(s.X, s.Y) * 0.35 then
                    local c = d.BackgroundColor3
                    local br = (c.R + c.G + c.B) / 3
                    if d.BackgroundTransparency < 0.9 and br > 0.22 then
                        table.insert(cands, d)
                    end
                end
            end
        end
    end

    -- fallback: find labels "1","2","3" and take their parents
    if #cands < 3 then
        for _, d in ipairs(PG:GetDescendants()) do
            if d:IsA("TextLabel") and d.Visible then
                local t = (d.Text or ""):upper()
                if t == "1" or t == "2" or t == "3" then
                    local p = d.Parent
                    if p and p:IsA("GuiObject") and p.Visible then
                        local c = p.BackgroundColor3
                        local br = (c.R + c.G + c.B) / 3
                        if p.BackgroundTransparency < 0.9 and br > 0.22 then
                            table.insert(cands, p)
                        end
                    end
                end
            end
        end
    end

    table.sort(cands, function(a, b) return a.AbsolutePosition.X < b.AbsolutePosition.X end)

    local palette, seen = {}, {}
    for _, c in ipairs(cands) do
        local col = c.BackgroundColor3
        local key = string.format("%.2f_%.2f_%.2f", col.R, col.G, col.B)
        if not seen[key] then
            seen[key] = true
            table.insert(palette, { btn = c, color = col })
            if #palette >= 3 then break end
        end
    end

    if #palette < 3 then
        -- Ivory Coast fallback
        local fb = {
            { color = Color3.fromRGB(255, 128, 0) },
            { color = Color3.fromRGB(255, 255, 255) },
            { color = Color3.fromRGB(0, 150, 90) },
        }
        for i = 1, 3 do
            if not palette[i] then palette[i] = fb[i] end
        end
    end
    return palette
end

-- ================= GRID =================
local function cells_from_container(container)
    local cells = {}
    for _, c in ipairs(container:GetChildren()) do
        if is_squareish(c, 8, 70) then table.insert(cells, c) end
    end
    if #cells < 30 then
        cells = {}
        for _, c in ipairs(container:GetDescendants()) do
            if is_squareish(c, 8, 70) then table.insert(cells, c) end
        end
    end
    return cells
end

local function find_grid()
    local best_container, best_cells, best_area = nil, nil, math.huge

    for _, d in ipairs(PG:GetDescendants()) do
        if d:IsA("GuiObject") and d.Visible then
            local cnt = 0
            for _, c in ipairs(d:GetChildren()) do
                if is_squareish(c, 8, 70) then cnt = cnt + 1 end
            end
            if cnt >= 30 then
                local area = d.AbsoluteSize.X * d.AbsoluteSize.Y
                if not best_cells or cnt > #best_cells or (cnt == #best_cells and area < best_area) then
                    best_container, best_cells, best_area = d, cells_from_container(d), area
                end
            end
        end
    end

    if not best_cells then
        -- last resort: container with many squareish descendants
        for _, d in ipairs(PG:GetDescendants()) do
            if d:IsA("GuiObject") and d.Visible then
                local cnt = 0
                for _, c in ipairs(d:GetDescendants()) do
                    if is_squareish(c, 8, 70) then cnt = cnt + 1 end
                end
                if cnt >= 30 then
                    local area = d.AbsoluteSize.X * d.AbsoluteSize.Y
                    if not best_cells or cnt > #best_cells then
                        best_container, best_cells, best_area = d, cells_from_container(d), area
                    end
                end
            end
        end
    end

    return best_container, best_cells
end

local function cluster_positions(values, tol)
    tol = tol or 4
    table.sort(values)
    local clusters = {}
    for _, v in ipairs(values) do
        if #clusters == 0 or math.abs(v - clusters[#clusters][#clusters[#clusters]]) > tol then
            table.insert(clusters, { v })
        else
            table.insert(clusters[#clusters], v)
        end
    end
    local centers = {}
    for _, cl in ipairs(clusters) do
        local sum = 0
        for _, v in ipairs(cl) do sum = sum + v end
        table.insert(centers, sum / #cl)
    end
    return centers
end

local function prepare_layout(cells)
    local xs, ys = {}, {}
    for _, c in ipairs(cells) do
        local p, s = c.AbsolutePosition, c.AbsoluteSize
        table.insert(xs, p.X + s.X * 0.5)
        table.insert(ys, p.Y + s.Y * 0.5)
    end
    local colCenters = cluster_positions(xs, 4)
    local rowCenters = cluster_positions(ys, 4)

    local function nearest_index(centers, v)
        local bi, bd = 1, math.huge
        for i, c in ipairs(centers) do
            local d = math.abs(c - v)
            if d < bd then bd = d; bi = i end
        end
        return bi
    end

    for _, c in ipairs(cells) do
        local p, s = c.AbsolutePosition, c.AbsoluteSize
        c._col = nearest_index(colCenters, p.X + s.X * 0.5)
        c._row = nearest_index(rowCenters, p.Y + s.Y * 0.5)
    end

    return #colCenters, #rowCenters
end

-- ================= TARGET FLAG IMAGE =================
local function find_flag_image()
    local label = find_label("TARGET")
    local panel = label and label.Parent or nil
    local best, bestArea = nil, 0
    if panel then
        for _, d in ipairs(panel:GetDescendants()) do
            if d:IsA("ImageLabel") and d.Visible then
                local s = d.AbsoluteSize
                local area = s.X * s.Y
                if area > bestArea and s.X >= 30 and s.Y >= 20 then
                    best, bestArea = d, area
                end
            end
        end
    end
    return best
end

-- ================= PIXEL SAMPLING =================
local gp = nil
pcall(function()
    if type(getpixel) == "function" then gp = getpixel
    elseif type(getpx) == "function" then gp = getpx
    elseif type(getPixel) == "function" then gp = getPixel end
end)

local function sample_color(x, y)
    if not gp then return nil end
    local ok, res = pcall(gp, math.floor(x), math.floor(y))
    if not ok or not res then return nil end
    local r, g, b
    if type(res) == "table" then
        r = res.r or res.R or res[1]
        g = res.g or res.G or res[2]
        b = res.b or res.B or res[3]
    elseif type(res) == "userdata" then
        local ok2, rr = pcall(function() return res.R end)
        if ok2 and rr then r, g, b = res.R, res.G, res.B end
    elseif type(res) == "number" then
        r = bit32.band(bit32.rshift(res, 16), 255) / 255
        g = bit32.band(bit32.rshift(res, 8), 255) / 255
        b = bit32.band(res, 255) / 255
    end
    if r and g and b then return Color3.new(r, g, b) end
    return nil
end

-- ================= PATTERN =================
local function compute_pattern(flagImg, palette, nCols, nRows)
    local function nearest_pal(col)
        if not col then return nil end
        local bi, bd = nil, math.huge
        for i, p in ipairs(palette) do
            local d = cdist(col, p.color)
            if d < bd then bd = d; bi = i end
        end
        return bi
    end

    local pattern = { vertical = {}, horizontal = {} }
    local use_gp = gp ~= nil and flagImg ~= nil
    local orientation = CONFIG.FORCE_HORIZONTAL and "horizontal" or "vertical"

    if use_gp then
        local px, py = flagImg.AbsolutePosition.X, flagImg.AbsolutePosition.Y
        local pw, ph = flagImg.AbsoluteSize.X, flagImg.AbsoluteSize.Y

        local grid = {}
        for i = 1, 3 do
            grid[i] = {}
            for j = 1, 3 do
                grid[i][j] = sample_color(px + pw * ((i - 0.5) / 3), py + ph * ((j - 0.5) / 3))
            end
        end

        local function diff(a, b)
            if not a or not b then return 0 end
            return cdist(a, b)
        end

        local dx = diff(grid[1][2], grid[3][2]) + diff(grid[1][1], grid[3][1]) + diff(grid[1][3], grid[3][3])
        local dy = diff(grid[2][1], grid[2][3]) + diff(grid[1][1], grid[1][3]) + diff(grid[3][1], grid[3][3])

        if not CONFIG.FORCE_HORIZONTAL then
            if dy > dx * 1.2 then orientation = "horizontal"
            elseif dx > dy * 1.2 then orientation = "vertical" end
        end
    end

    if orientation == "vertical" then
        if use_gp then
            local px, py = flagImg.AbsolutePosition.X, flagImg.AbsolutePosition.Y
            local pw, ph = flagImg.AbsoluteSize.X, flagImg.AbsoluteSize.Y
            for c = 1, nCols do
                local x = px + pw * ((c - 0.5) / nCols)
                local votes = {}
                for _, fy in ipairs({ 0.25, 0.5, 0.75 }) do
                    local idx = nearest_pal(sample_color(x, py + ph * fy))
                    if idx then votes[idx] = (votes[idx] or 0) + 1 end
                end
                local bi, bv = nil, 0
                for idx, v in pairs(votes) do if v > bv then bv = v; bi = idx end end
                pattern.vertical[c] = bi
            end
        else
            local third = math.max(1, math.floor(nCols / 3))
            for c = 1, nCols do
                pattern.vertical[c] = math.min(3, math.floor((c - 1) / third) + 1)
            end
        end
    end

    if orientation == "horizontal" then
        if use_gp then
            local px, py = flagImg.AbsolutePosition.X, flagImg.AbsolutePosition.Y
            local pw, ph = flagImg.AbsoluteSize.X, flagImg.AbsoluteSize.Y
            for r = 1, nRows do
                local y = py + ph * ((r - 0.5) / nRows)
                local votes = {}
                for _, fx in ipairs({ 0.25, 0.5, 0.75 }) do
                    local idx = nearest_pal(sample_color(px + pw * fx, y))
                    if idx then votes[idx] = (votes[idx] or 0) + 1 end
                end
                local bi, bv = nil, 0
                for idx, v in pairs(votes) do if v > bv then bv = v; bi = idx end end
                pattern.horizontal[r] = bi
            end
        else
            local third = math.max(1, math.floor(nRows / 3))
            for r = 1, nRows do
                pattern.horizontal[r] = math.min(3, math.floor((r - 1) / third) + 1)
            end
        end
    end

    return pattern, orientation
end

-- ================= PAINT =================
local function repaint_cell(cell, palBtn, targetColor)
    if same_color(cell.BackgroundColor3, targetColor, CONFIG.COLOR_TOL) then return false end
    local before = cell.BackgroundColor3

    for _ = 1, CONFIG.RETRIES do
        click_gui(palBtn)
        task.wait(0.02)
        click_gui(cell)
        task.wait(CONFIG.CLICK_DELAY)

        if not CONFIG.VERIFY then return true end
        if same_color(cell.BackgroundColor3, targetColor, CONFIG.COLOR_TOL) then return true end
        -- if color never changed after click, don't loop forever
        if same_color(cell.BackgroundColor3, before, 0.005) and not same_color(before, targetColor, CONFIG.COLOR_TOL) then
            -- maybe cell uses ImageColor3
            pcall(function() if cell.ImageColor3 then before = cell.ImageColor3; targetColor = targetColor end end)
        end
    end
    return false
end

local function try_auto_submit()
    local btn = nil
    for _, d in ipairs(PG:GetDescendants()) do
        if (d:IsA("TextButton") or d:IsA("ImageButton")) and d.Visible then
            local txt = (d.Text or ""):upper()
            if txt:find("SUBMIT", 1, true) then btn = d; break end
        end
    end
    if btn then click_gui(btn) end
end

local function run_paint()
    statusTx = "scanning..."
    local palette = find_palette()
    local container, cells = find_grid()
    local flagImg = find_flag_image()

    if not cells or #cells < 30 then
        statusTx = "grid not found"
        return
    end

    local nCols, nRows = prepare_layout(cells)
    if nCols < 3 or nRows < 3 then
        statusTx = "grid layout invalid"
        return
    end

    local pattern, orientation = compute_pattern(flagImg, palette, nCols, nRows)
    infoTx = string.format("pal:%d cells:%d %dx%d %s", #palette, #cells, nCols, nRows, orientation)

    statusTx = "painting..."
    progress.done = 0
    progress.total = #cells

    local cellAt = {}
    for _, c in ipairs(cells) do
        cellAt[c._row] = cellAt[c._row] or {}
        cellAt[c._row][c._col] = c
    end

    if orientation == "vertical" then
        for c = 1, nCols do
            if not running then break end
            local idx = pattern.vertical[c]
            if idx then
                local pal = palette[idx]
                for r = 1, nRows do
                    if not running then break end
                    local cell = cellAt[r] and cellAt[r][c]
                    if cell then
                        repaint_cell(cell, pal.btn, pal.color)
                        progress.done = progress.done + 1
                    end
                end
            end
        end
    else
        for r = 1, nRows do
            if not running then break end
            local idx = pattern.horizontal[r]
            if idx then
                local pal = palette[idx]
                for c = 1, nCols do
                    if not running then break end
                    local cell = cellAt[r] and cellAt[r][c]
                    if cell then
                        repaint_cell(cell, pal.btn, pal.color)
                        progress.done = progress.done + 1
                    end
                end
            end
        end
    end

    if running and CONFIG.AUTO_SUBMIT then
        task.wait(0.2)
        try_auto_submit()
    end
    statusTx = running and "done" or "stopped"
    running = false
end

-- ================= GUI =================
local function build_gui()
    local old = PG:FindFirstChild("FlagPainterGui")
    if old then old:Destroy() end

    local gui = Instance.new("ScreenGui")
    gui.Name = "FlagPainterGui"
    gui.ResetOnSpawn = false
    gui.Parent = PG

    local frame = Instance.new("Frame", gui)
    frame.Size = UDim2.new(0, 300, 0, 260)
    frame.Position = UDim2.new(0, 20, 0.5, -130)
    frame.BackgroundColor3 = Color3.fromRGB(20, 22, 28)
    frame.BorderSizePixel = 0
    frame.Active = true
    frame.Draggable = true
    Instance.new("UICorner", frame).CornerRadius = UDim.new(0, 12)
    local stroke = Instance.new("UIStroke", frame)
    stroke.Color = Color3.fromRGB(70, 75, 95)
    stroke.Thickness = 1.2

    local title = Instance.new("TextLabel", frame)
    title.Size = UDim2.new(1, 0, 0, 36)
    title.Position = UDim2.new(0, 0, 0, 4)
    title.BackgroundTransparency = 1
    title.Text = "FLAG PAINTER"
    title.TextColor3 = Color3.fromRGB(235, 240, 245)
    title.Font = Enum.Font.GothamBold
    title.TextSize = 15

    local function toggle(y, label, key)
        local row = Instance.new("Frame", frame)
        row.Size = UDim2.new(1, -24, 0, 34)
        row.Position = UDim2.new(0, 12, 0, y)
        row.BackgroundColor3 = Color3.fromRGB(30, 33, 42)
        row.BorderSizePixel = 0
        Instance.new("UICorner", row).CornerRadius = UDim.new(0, 8)

        local lbl = Instance.new("TextLabel", row)
        lbl.Size = UDim2.new(1, -75, 1, 0)
        lbl.Position = UDim2.new(0, 12, 0, 0)
        lbl.BackgroundTransparency = 1
        lbl.Text = label
        lbl.TextColor3 = Color3.fromRGB(210, 215, 225)
        lbl.Font = Enum.Font.Gotham
        lbl.TextSize = 12
        lbl.TextXAlignment = Enum.TextXAlignment.Left

        local btn = Instance.new("TextButton", row)
        btn.Size = UDim2.new(0, 54, 0, 22)
        btn.Position = UDim2.new(1, -62, 0.5, -11)
        btn.BackgroundColor3 = CONFIG[key] and Color3.fromRGB(55, 180, 100) or Color3.fromRGB(60, 64, 75)
        btn.BorderSizePixel = 0
        btn.Text = CONFIG[key] and "ON" or "OFF"
        btn.TextColor3 = Color3.fromRGB(245, 245, 250)
        btn.Font = Enum.Font.GothamBold
        btn.TextSize = 10
        Instance.new("UICorner", btn).CornerRadius = UDim.new(0, 6)

        btn.MouseButton1Click:Connect(function()
            CONFIG[key] = not CONFIG[key]
            btn.Text = CONFIG[key] and "ON" or "OFF"
            btn.BackgroundColor3 = CONFIG[key] and Color3.fromRGB(55, 180, 100) or Color3.fromRGB(60, 64, 75)
        end)
    end

    toggle(44, "Force Horizontal", "FORCE_HORIZONTAL")
    toggle(80, "Auto Submit", "AUTO_SUBMIT")

    local statusLbl = Instance.new("TextLabel", frame)
    statusLbl.Size = UDim2.new(1, -24, 0, 20)
    statusLbl.Position = UDim2.new(0, 12, 0, 122)
    statusLbl.BackgroundTransparency = 1
    statusLbl.TextColor3 = Color3.fromRGB(140, 220, 180)
    statusLbl.Font = Enum.Font.Code
    statusLbl.TextSize = 11
    statusLbl.TextXAlignment = Enum.TextXAlignment.Left
    statusLbl.Text = "status: idle"

    local infoLbl = Instance.new("TextLabel", frame)
    infoLbl.Size = UDim2.new(1, -24, 0, 20)
    infoLbl.Position = UDim2.new(0, 12, 0, 144)
    infoLbl.BackgroundTransparency = 1
    infoLbl.TextColor3 = Color3.fromRGB(120, 140, 170)
    infoLbl.Font = Enum.Font.Code
    infoLbl.TextSize = 10
    infoLbl.TextXAlignment = Enum.TextXAlignment.Left
    infoLbl.Text = "info: —"

    local progLbl = Instance.new("TextLabel", frame)
    progLbl.Size = UDim2.new(1, -24, 0, 20)
    progLbl.Position = UDim2.new(0, 12, 0, 166)
    progLbl.BackgroundTransparency = 1
    progLbl.TextColor3 = Color3.fromRGB(200, 200, 215)
    progLbl.Font = Enum.Font.Code
    progLbl.TextSize = 11
    progLbl.TextXAlignment = Enum.TextXAlignment.Left
    progLbl.Text = "0 / 0"

    local startBtn = Instance.new("TextButton", frame)
    startBtn.Size = UDim2.new(1, -24, 0, 34)
    startBtn.Position = UDim2.new(0, 12, 1, -46)
    startBtn.BackgroundColor3 = Color3.fromRGB(55, 165, 95)
    startBtn.BorderSizePixel = 0
    startBtn.Text = "PAINT"
    startBtn.TextColor3 = Color3.fromRGB(250, 250, 252)
    startBtn.Font = Enum.Font.GothamBold
    startBtn.TextSize = 13
    Instance.new("UICorner", startBtn).CornerRadius = UDim.new(0, 8)

    startBtn.MouseButton1Click:Connect(function()
        if running then
            running = false
            startBtn.Text = "PAINT"
            startBtn.BackgroundColor3 = Color3.fromRGB(55, 165, 95)
            return
        end
        running = true
        startBtn.Text = "STOP"
        startBtn.BackgroundColor3 = Color3.fromRGB(185, 60, 65)
        task.spawn(function()
            local ok, err = pcall(run_paint)
            if not ok then
                statusTx = "error: " .. tostring(err)
                running = false
            end
            startBtn.Text = "PAINT"
            startBtn.BackgroundColor3 = Color3.fromRGB(55, 165, 95)
        end)
    end)

    task.spawn(function()
        while gui.Parent do
            statusLbl.Text = "status: " .. statusTx
            infoLbl.Text = "info: " .. infoTx
            progLbl.Text = string.format("%d / %d", progress.done, progress.total)
            task.wait(0.15)
        end
    end)
end

build_gui() 