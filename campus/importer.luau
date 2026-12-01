-- Shared importer for Studio MCP or a trusted Studio plugin. No HTTP or uploads.
-- Install once as _G.CampusImport, then call it with decoded scene.json chunks.
local function import(data, parent)
    parent = parent or workspace
    local root = parent:FindFirstChild("CampusToRobloxPreview")
    if not root then
        root = Instance.new("Model")
        root.Name = "CampusToRobloxPreview"
        root:SetAttribute("GeneratedBy", "CampusToRoblox/0.1")
        root.Parent = parent
    end
    assert(root:GetAttribute("GeneratedBy") == "CampusToRoblox/0.1", "Refusing to modify unrelated model")
    if data.p then
        data.parts = {}
        for _, r in data.p do
            table.insert(data.parts, {model=data.models[r[1]], name=data.names[r[2]],pos={r[3],r[4],r[5]},
                size={r[6],r[7],r[8]},color=data.colors[r[9]],material=data.materials[r[10]],
                rotation=data.rotations[r[11]],shape=data.shapes[r[12]],collide=r[13]==1,text=data.texts[r[14]]})
        end
    end
    local staging = Instance.new("Model")
    staging.Name = "Batch_" .. tostring(data.batch or #root:GetChildren()+1)
    local scale = data.studs_per_m or 3.5714285714
    for _, p in data.parts do
        local folder = staging
        for name in string.gmatch(p.model, "[^/]+") do
            local child = folder:FindFirstChild(name)
            if not child then
                child = Instance.new("Model")
                child.Name = name
                if folder ~= staging then child.ModelStreamingMode = Enum.ModelStreamingMode.Atomic end
                child.Parent = folder
            end
            folder = child
        end
        local part = Instance.new(p.shape == "Wedge" and "WedgePart" or p.shape == "Spawn" and "SpawnLocation" or "Part")
        part.Name = p.name
        part.Anchored = true
        part.CanCollide = p.collide
        part.CanQuery = p.collide
        part.CanTouch = false
        part.CastShadow = p.name ~= "Window" and p.name ~= "Cornice" and p.name ~= "Surface"
        part.Size = Vector3.new(unpack(p.size)) * scale
        part.CFrame = CFrame.new(p.pos[1]*scale,p.pos[2]*scale,p.pos[3]*scale,unpack(p.rotation))
        part.Color = Color3.fromHex(p.color)
        part.Material = Enum.Material[p.material]
        part.Transparency = p.transparency or 0
        part.TopSurface = Enum.SurfaceType.Smooth
        part.BottomSurface = Enum.SurfaceType.Smooth
        if p.shape == "Ball" then part.Shape = Enum.PartType.Ball end
        if p.shape == "Spawn" then part.Neutral = true; part.Duration = 0 end
        part.Parent = folder
        if p.text and #p.text > 0 then
            for _, face in {Enum.NormalId.Front,Enum.NormalId.Back} do
                local gui = Instance.new("SurfaceGui")
                gui.Face = face
                gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
                gui.PixelsPerStud = 32
                local label = Instance.new("TextLabel")
                label.Size = UDim2.fromScale(1,1)
                label.BackgroundTransparency = 1
                label.Text = p.text
                label.TextColor3 = Color3.fromRGB(248,239,207)
                label.TextScaled = true
                label.Font = Enum.Font.GothamMedium
                label.Parent = gui
                gui.Parent = part
            end
        end
    end
    staging.Parent = root
    task.wait()
    return root
end
_G.CampusImport = import
return import
