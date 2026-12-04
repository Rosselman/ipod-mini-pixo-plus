#ifndef ENHANCED_141_BROWSE_BACKSTACK_H
#define ENHANCED_141_BROWSE_BACKSTACK_H

int browse_backstack_is_active(void);
void bb_capture_before_browse(unsigned char *ui);
void bb_discard_snap(void);
int bb_unwind_to_detour_base(unsigned char *ui);
void bb_reset_dest_list(unsigned int view_id);
void bb_reset_all(void);
void bb_on_pop_pre(unsigned char *app, unsigned int target_atom);
void bb_on_pop_post(unsigned char *app);

#endif
