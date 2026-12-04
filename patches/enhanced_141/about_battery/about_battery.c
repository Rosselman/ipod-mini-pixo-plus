/* Live 1% battery percentage formatter for Settings -> About (Mini 2G 1.4.1).
 * Reads the shared zero-I2C cached percentage from common/battery_pct.c.
 */
#include "battery_pct.h"

void about_battery_format(void *ui, char *buf) {
    batt_pct_format_current(ui, buf);
}
