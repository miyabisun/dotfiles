vim.opt.number = true
vim.opt.relativenumber = false
vim.opt.clipboard = ""
vim.opt.smartindent = true
vim.opt.tabstop = 2
vim.opt.softtabstop = 2
vim.opt.shiftwidth = 2
vim.opt.expandtab = true
vim.opt.ignorecase = true
vim.opt.smartcase = true
vim.opt.termguicolors = true
vim.opt.scrolloff = 8
vim.opt.signcolumn = "yes"
vim.opt.cursorline = true
vim.opt.mouse = ""

-- Use ripgrep for :grep
vim.opt.grepprg = "rg --vimgrep --smart-case"
vim.opt.grepformat = "%f:%l:%c:%m"

-- Disable swap, backup, and persistent undo files
vim.opt.swapfile = false
vim.opt.backup = false
vim.opt.undofile = false
