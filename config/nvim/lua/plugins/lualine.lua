return {
  "nvim-lualine/lualine.nvim",
  config = function()
    local lsp_progress = {}

    local function refresh_lualine()
      pcall(function()
        require("lualine").refresh({ place = { "statusline" } })
      end)
    end

    local group = vim.api.nvim_create_augroup("LualineLspProgress", { clear = true })

    vim.api.nvim_create_autocmd("LspProgress", {
      group = group,
      callback = function(ev)
        local params = ev.data and ev.data.params
        local val = params and params.value
        if not val then return end

        local client_id = ev.data.client_id
        local key = client_id .. ":" .. tostring(params.token)
        if val.kind == "end" then
          lsp_progress[key] = nil
        else
          local prev = lsp_progress[key] or {}
          lsp_progress[key] = {
            client_id = client_id,
            title = val.title or prev.title,
            message = val.message or prev.message,
            percentage = val.percentage or prev.percentage,
          }
        end
        refresh_lualine()
      end,
    })

    vim.api.nvim_create_autocmd("LspAttach", {
      group = group,
      callback = refresh_lualine,
    })

    vim.api.nvim_create_autocmd("LspDetach", {
      group = group,
      callback = function(ev)
        local client_id = ev.data and ev.data.client_id
        if client_id then
          for key, item in pairs(lsp_progress) do
            if item.client_id == client_id then
              lsp_progress[key] = nil
            end
          end
        end
        refresh_lualine()
      end,
    })

    local function lsp_status()
      local clients = vim.lsp.get_clients({ bufnr = 0 })
      if #clients == 0 then return "" end

      local by_id = {}
      local names = {}
      for _, client in ipairs(clients) do
        by_id[client.id] = client.name
        table.insert(names, client.name)
      end

      local active = {}
      for _, item in pairs(lsp_progress) do
        local name = by_id[item.client_id]
        if name then
          local parts = {}
          if item.title and item.title ~= "" then table.insert(parts, item.title) end
          if item.message and item.message ~= "" and item.message ~= item.title then
            table.insert(parts, item.message)
          end
          local text = table.concat(parts, ": ")
          if item.percentage then
            text = text ~= "" and string.format("%s (%d%%)", text, item.percentage)
              or string.format("%d%%", item.percentage)
          end
          table.insert(active, text ~= "" and (name .. ": " .. text) or (name .. ": working..."))
        end
      end

      local out = #active > 0
        and table.concat(active, " | ")
        or ("LSP: " .. table.concat(names, ", "))
      return (out:gsub("%%", "%%%%"))
    end

    require("lualine").setup({
      options = {
        icons_enabled = false,
        theme = "auto",
        component_separators = { left = "|", right = "|" },
        section_separators = { left = "", right = "" },
      },
      sections = {
        lualine_x = { lsp_status, "encoding", "fileformat", "filetype" },
      },
    })
  end,
}
