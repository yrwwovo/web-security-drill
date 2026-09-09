"""Resolver 注册表：resolver_type → Resolver 实例。"""

from app.challenges.resolvers import (AppointmentDoctorStaffResolver,
                                      DoctorStaffNoResolver,
                                      Q04IdCardResolver,
                                      Q06BatchCodeResolver,
                                      StaticAnswerResolver)

RESOLVERS = {
    StaticAnswerResolver.resolver_type: StaticAnswerResolver(),
    AppointmentDoctorStaffResolver.resolver_type: AppointmentDoctorStaffResolver(),
    Q04IdCardResolver.resolver_type: Q04IdCardResolver(),
    DoctorStaffNoResolver.resolver_type: DoctorStaffNoResolver(),
    Q06BatchCodeResolver.resolver_type: Q06BatchCodeResolver(),
}


def get_resolver(resolver_type):
    return RESOLVERS.get(resolver_type)
