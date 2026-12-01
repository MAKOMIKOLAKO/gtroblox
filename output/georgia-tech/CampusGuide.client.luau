local Players = game:GetService("Players")
local Input = game:GetService("UserInputService")
local player = Players.LocalPlayer
local gui = Instance.new("ScreenGui")
gui.Name = "CampusGuide"
gui.ResetOnSpawn = false
local function label(name,text,size,position,textSize,bg)
    local l = Instance.new("TextLabel")
    l.Name = name; l.Text = text; l.Size = size; l.Position = position
    l.Font = Enum.Font.GothamMedium; l.TextSize = textSize
    l.TextColor3 = Color3.fromRGB(247,243,225)
    l.BackgroundColor3 = Color3.fromRGB(30,48,51)
    l.BackgroundTransparency = bg or .12
    local corner=Instance.new("UICorner");corner.CornerRadius=UDim.new(0,8);corner.Parent=l
    l.Parent=gui
    return l
end
label("Campus","Georgia Institute of Technology",UDim2.new(0,430,0,48),UDim2.fromOffset(20,20),18)
label("Controls","Explore campus  ·  WASD move  ·  Space jump  ·  Shift run",UDim2.new(0,430,0,30),UDim2.fromOffset(20,72),12,.2)
label("Attribution","© OpenStreetMap contributors · ODbL 1.0 | Procedural architecture",UDim2.new(0,470,0,24),UDim2.new(0,20,1,-34),11,.25)
gui.Parent=player:WaitForChild("PlayerGui")
local function speed(value)
    local human=player.Character and player.Character:FindFirstChildOfClass("Humanoid")
    if human then human.WalkSpeed=value end
end
Input.InputBegan:Connect(function(key,processed)
    if not processed and key.KeyCode==Enum.KeyCode.LeftShift then speed(30) end
end)
Input.InputEnded:Connect(function(key)
    if key.KeyCode==Enum.KeyCode.LeftShift then speed(20) end
end)
