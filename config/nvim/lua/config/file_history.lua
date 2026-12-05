local files = {}

local function remember(buf)
  local path = vim.api.nvim_buf_get_name(buf)
  if vim.bo[buf].buftype ~= "" or path == "" or vim.fn.isdirectory(path) == 1 then return end
  for i, file in ipairs(files) do
    if file == path then
      table.remove(files, i)
      break
    end
  end
  table.insert(files, 1, path)
end

vim.api.nvim_create_autocmd({ "BufEnter", "BufFilePost" }, {
  group = vim.api.nvim_create_augroup("SessionFileHistory", { clear = true }),
  callback = function(event) remember(event.buf) end,
})
remember(0)

return {
  open = function()
    local fzf = require("fzf-lua")
    fzf.fzf_exec(vim.list_slice(files), {
      prompt = "Session files> ",
      winopts = { split = "botright 10new" },
      previewer = false,
      fzf_opts = { ["--no-sort"] = true, ["--multi"] = false },
      actions = { enter = fzf.actions.file_edit },
    })
  end,
}
