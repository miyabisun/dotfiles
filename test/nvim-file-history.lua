vim.opt.rtp:prepend(vim.fn.getcwd() .. '/config/nvim')
local scratch = vim.fn.tempname()
vim.fn.mkdir(scratch, 'p')
scratch = vim.uv.fs_realpath(scratch)
local first, second = scratch .. '/first file.txt', scratch .. '/second.txt'
vim.fn.writefile({ 'first' }, first)
vim.fn.writefile({ 'second' }, second)
local entries, options
package.preload['fzf-lua'] = function()
  return {
    fzf_exec = function(items, opts) entries, options = vim.deepcopy(items), opts end,
    actions = { file_edit = function() end },
  }
end
local function check()
  vim.v.oldfiles = { scratch .. '/previous-session.txt' }
  require('config.keymaps')
  local function history()
    entries = nil
    vim.cmd('normal zb')
    assert(entries, 'zb must open the session history picker')
    return entries
  end
  assert(#history() == 0, 'history starts empty, without persisted oldfiles')
  vim.cmd.edit(vim.fn.fnameescape(first))
  vim.cmd.edit(vim.fn.fnameescape(second))
  vim.cmd.edit(vim.fn.fnameescape(first))
  assert(vim.deep_equal(history(), { first, second }), 'deduplicate and order by latest visit')
  local first_buf = vim.api.nvim_get_current_buf()
  vim.cmd.bdelete()
  assert(not vim.bo[first_buf].buflisted, 'test must remove the buffer from the list')
  local after_delete = history()
  assert(vim.tbl_contains(after_delete, first), 'deleted buffers remain in session history')
  vim.cmd.enew()
  local special = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_name(special, 'terminal://history-test')
  vim.api.nvim_set_current_buf(special)
  assert(vim.deep_equal(history(), after_delete), 'unnamed and special buffers are excluded')
  vim.cmd.edit(vim.fn.fnameescape(scratch))
  assert(vim.deep_equal(history(), after_delete), 'directories are excluded')
  assert(options.winopts.split == 'botright 10new', 'picker uses a ten-line bottom split')
  assert(options.previewer == false, 'no preview pane')
  assert(options.actions.enter == require('fzf-lua').actions.file_edit, 'Enter opens the selected file')
end
local ok, err = xpcall(check, debug.traceback)
vim.fn.delete(scratch, 'rf')
if not ok then io.stderr:write(err .. '\n'); vim.cmd('cquit 1') end
io.write('session file history checks passed\n')
vim.cmd('qa!')
