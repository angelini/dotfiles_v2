rex.action{
  name = "open_kata_workstream",
  title = "Open Kata Workstream…",
  category = "Development",
  args = { issue = "string?", agent = "string?" },
  run = function(ctx, args)
    if not ctx.session_id then error("Select a Rex session first.", 0) end
    local issue = args.issue or rex.ui.input{
      title = "Open Kata Workstream",
      placeholder = "Dev Env#abcd or LIM-1253",
      confirm = "Open in Rex",
    }
    if issue == nil then return end
    local script = debug.getinfo(1, "S").source:gsub("^@", ""):match("^(.*)/[^/]+$")
    local function open(agent)
      local result, err = rex.exec(
        {"python3", script .. "/open-workstream.py", ctx.session_id, issue, agent},
        {timeout = 25}
      )
      if not result then error(err, 0) end
      if not result.ok then error(result.stderr, 0) end
      local target = result.stdout:match("^%s*(.-)%s*$")
      if target ~= "choose agent" and ctx.origin ~= "api" and ctx.client_id then
        rex.client.queue("session.select", rex.json.decode(target))
      end
      return target
    end
    if open(args.agent or "") ~= "choose agent" then return end
    local agent = rex.ui.pick{
      title = "Choose an agent",
      items = {
        { id = "codex", title = "Codex" },
        { id = "claude", title = "Claude Code" },
      },
    }
    if agent == nil then return end
    open(agent)
  end,
}
