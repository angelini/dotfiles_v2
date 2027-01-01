local script = debug.getinfo(1, "S").source:gsub("^@", ""):match("^(.*)/[^/]+$")
local function workstream(...)
  local result, err = rex.exec({"python3", script .. "/open-workstream.py", ...}, {timeout = 25})
  if not result then error(err, 0) end
  if not result.ok then error(result.stderr, 0) end
  return result.stdout:match("^%s*(.-)%s*$")
end

local function select_tab(ctx, target)
  if ctx.origin ~= "api" and ctx.client_id then
    rex.client.queue("session.select", target)
  end
  return target
end

local function choose_agent()
  return rex.ui.pick{
    title = "Choose an agent",
    items = {
      { id = "codex", title = "Codex" },
      { id = "claude", title = "Claude Code" },
    },
  }
end

local function open_workstream(ctx, issue, agent)
  local target = workstream(ctx.session_id, issue, agent or "")
  if target == "choose agent" then
    agent = choose_agent()
    if agent == nil then return end
    target = workstream(ctx.session_id, issue, agent)
  end
  return select_tab(ctx, rex.json.decode(target))
end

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
    return open_workstream(ctx, issue, args.agent)
  end,
}

local function offer_open(ctx, target, agent)
  local choice = rex.ui.pick{
    title = target.issue .. " is already tracked",
    items = {{ id = "open", title = "Open " .. target.workstream }},
  }
  if choice == "open" then
    return open_workstream(ctx, target.issue, agent)
  end
end

rex.action{
  name = "track_linear_issue_in_kata",
  title = "Track Linear Issue in Kata…",
  category = "Development",
  args = { issue = "string?", project = "string?", agent = "string?" },
  run = function(ctx, args)
    if not ctx.session_id then error("Select a Rex session first.", 0) end
    local issue = args.issue or rex.ui.input{
      title = "Track Linear Issue in Kata",
      placeholder = "LIM-1254 or Linear issue URL",
      confirm = "Continue",
    }
    if issue == nil then return end
    local target = rex.json.decode(workstream("--track", ctx.session_id, issue))
    if target.status == "open" then
      return offer_open(ctx, target, args.agent)
    end
    local project = args.project
    if project == nil then
      local checkout = rex.ui.pick{
        title = "Choose the primary checkout",
        items = {
          { id = "default", title = target.project },
          { id = "other", title = "Enter a checkout path…" },
        },
      }
      if checkout == nil then return end
      if checkout == "default" then
        project = target.project
      else
        project = rex.ui.input{
          title = "Primary Limrun checkout",
          placeholder = "~/repos/limrun",
          confirm = "Use checkout",
        }
        if project == nil then return end
      end
    end
    local agent = args.agent or choose_agent()
    if agent == nil then return end
    target = rex.json.decode(workstream("--track", ctx.session_id, issue, project, agent))
    if target.status == "open" then
      return offer_open(ctx, target, agent)
    end
    return select_tab(ctx, target)
  end,
}
